"""State of one tutor response, independent of WebSocket transport."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from app.lib.timing import TurnTimings

INTERRUPTED_MARKER = "[The tutor's reply was interrupted by the learner.]"
CUT_OFF_MARKER = "[The tutor's reply was cut off before it finished.]"


@dataclass
class ResponseTurn:
    turn_id: str
    input_id: str | None = None
    task: asyncio.Task | None = None
    text_parts: list[str] = field(default_factory=list)
    # Ordered reply parts: text parts and validated cards, in emission order.
    parts: list[dict[str, Any]] = field(default_factory=list)
    cancelled: bool = False
    error_stage: str | None = None
    error_message: str | None = None
    finish_reason: str | None = None
    usage: dict | None = None
    delta_sequence: int = 0
    audio_sequence: int = 0
    audio_samples: int = 0
    audio_bytes: int = 0
    audio_started: bool = False
    history_committed: bool = False
    text_complete: bool = False
    timings: TurnTimings = field(default_factory=TurnTimings)

    @property
    def text(self) -> str:
        """Ordinary text only; paragraphs separated by cards stay separate."""
        if not self.cards:
            return "".join(self.text_parts)
        texts = [part["data"]["text"].strip() for part in self.parts if part["type"] == "text"]
        return "\n\n".join(text for text in texts if text)

    @property
    def cards(self) -> list[dict[str, Any]]:
        return [part for part in self.parts if part["type"] != "text"]

    def add_text(self, text: str) -> int:
        """Extend the current text part, or start one after a card. Returns its index."""
        self.text_parts.append(text)
        if self.parts and self.parts[-1]["type"] == "text":
            data = self.parts[-1]["data"]
            data["text"] += text
        else:
            self.parts.append({"type": "text", "data": {"text": text}})
        return len(self.parts) - 1

    def add_card(self, card: dict[str, Any]) -> int:
        # Whitespace streamed before a card is paragraph spacing, not text.
        if self.parts and self.parts[-1]["type"] == "text":
            data = self.parts[-1]["data"]
            data["text"] = data["text"].rstrip()
        self.parts.append(card)
        return len(self.parts) - 1

    def snapshot_parts(self) -> list[dict[str, Any]] | None:
        """Persisted parts: only replies with a card need more than plain content."""
        if not self.cards:
            return None
        return [{"type": part["type"], "data": dict(part["data"])} for part in self.parts]
