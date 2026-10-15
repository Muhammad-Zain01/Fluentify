"""Separate `<json>` visual blocks from streamed tutor text before speech.

Text outside blocks is released as soon as it cannot be the start of an
opening tag. Block contents never leave the parser as text: a complete block is
validated and returned as a card, and anything else is discarded.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.domain.learning_ui import (
    MAX_BLOCK_BYTES,
    MAX_CARDS_PER_REPLY,
    CardError,
    parse_card,
)

OPEN_TAG = "<json>"
CLOSE_TAG = "</json>"


@dataclass(frozen=True)
class BlockText:
    text: str


@dataclass(frozen=True)
class BlockCard:
    card: dict[str, Any]


@dataclass(frozen=True)
class BlockDropped:
    """A delimited block that was not shown. Reasons never include card content."""

    reason: str


BlockItem = BlockText | BlockCard | BlockDropped

_TEXT, _BLOCK, _DISCARD = "text", "block", "discard"


def _held_suffix(text: str, tag: str) -> int:
    """Length of the longest suffix of `text` that could begin `tag`."""
    for length in range(min(len(tag) - 1, len(text)), 0, -1):
        if tag.startswith(text[-length:]):
            return length
    return 0


class VisualBlockParser:
    def __init__(
        self, *, max_cards: int = MAX_CARDS_PER_REPLY, max_block_bytes: int = MAX_BLOCK_BYTES
    ) -> None:
        self._max_cards = max_cards
        self._max_bytes = max_block_bytes
        self._state = _TEXT
        self._buffer = ""
        self._after_block = False
        self.cards = 0
        self._reset_block()

    def _reset_block(self) -> None:
        self._raw: list[str] = []
        self._tail = ""
        self._bytes = 0
        self._depth = 0
        self._started = False
        self._complete = False
        self._in_string = False
        self._escaped = False

    def feed(self, text: str) -> list[BlockItem]:
        self._buffer += text
        items: list[BlockItem] = []
        while self._buffer:
            if self._state == _TEXT:
                if not self._text_step(items):
                    break
            elif self._state == _BLOCK:
                self._block_step(items)
            elif not self._discard_step():
                break
        return items

    def finish(self) -> list[BlockItem]:
        """End of stream or cancellation: unfinished markers and blocks are discarded."""
        state, self._state, self._buffer = self._state, _TEXT, ""
        self._reset_block()
        return [BlockDropped("unfinished block")] if state != _TEXT else []

    def _text_step(self, items: list[BlockItem]) -> bool:
        if self._after_block:
            # Paragraph spacing around a card belongs to the layout, not the text.
            self._buffer = self._buffer.lstrip()
            if not self._buffer:
                return False
            self._after_block = False
        start = self._buffer.find(OPEN_TAG)
        if start >= 0:
            before = self._buffer[:start].rstrip()
            if before:
                items.append(BlockText(before))
            self._buffer = self._buffer[start + len(OPEN_TAG) :]
            self._state = _BLOCK
            self._reset_block()
            return True
        held = _held_suffix(self._buffer, OPEN_TAG)
        ready = self._buffer[: len(self._buffer) - held]
        self._buffer = self._buffer[len(ready) :]
        if ready:
            items.append(BlockText(ready))
        return False

    def _block_step(self, items: list[BlockItem]) -> None:
        buffer, self._buffer = self._buffer, ""
        for index, char in enumerate(buffer):
            self._bytes += len(char.encode("utf-8"))
            if self._bytes > self._max_bytes:
                self._discard(items, "oversized block", buffer[index:])
                return
            if not self._started:
                if char.isspace():
                    continue
                if char != "{":
                    self._discard(items, "block does not contain a JSON object", buffer[index:])
                    return
                self._started, self._depth = True, 1
                self._raw.append(char)
                continue
            if not self._complete:
                self._raw.append(char)
                self._track_json(char)
                continue
            self._tail += char
            tail = self._tail.lstrip()
            if tail == CLOSE_TAG:
                self._close(items)
                self._buffer = buffer[index + 1 :]
                return
            if not CLOSE_TAG.startswith(tail):
                self._discard(items, "unexpected content after JSON", tail + buffer[index + 1 :])
                return

    def _track_json(self, char: str) -> None:
        if self._in_string:
            if self._escaped:
                self._escaped = False
            elif char == "\\":
                self._escaped = True
            elif char == '"':
                self._in_string = False
        elif char == '"':
            self._in_string = True
        elif char in "{[":
            self._depth += 1
        elif char in "}]":
            self._depth -= 1
            self._complete = self._depth == 0

    def _close(self, items: list[BlockItem]) -> None:
        raw = "".join(self._raw)
        self._state, self._after_block = _TEXT, True
        self._reset_block()
        try:
            card = parse_card(raw)
        except CardError as error:
            items.append(BlockDropped(str(error)))
            return
        if self.cards >= self._max_cards:
            items.append(BlockDropped("card limit reached"))
            return
        self.cards += 1
        items.append(BlockCard(card))

    def _discard(self, items: list[BlockItem], reason: str, rest: str) -> None:
        """Skip to the next closing tag. Without one, the rest of the reply stays silent."""
        items.append(BlockDropped(reason))
        self._state, self._buffer = _DISCARD, rest
        self._reset_block()

    def _discard_step(self) -> bool:
        end = self._buffer.find(CLOSE_TAG)
        if end < 0:
            self._buffer = self._buffer[len(self._buffer) - _held_suffix(self._buffer, CLOSE_TAG) :]
            return False
        self._buffer = self._buffer[end + len(CLOSE_TAG) :]
        self._state, self._after_block = _TEXT, True
        return True
