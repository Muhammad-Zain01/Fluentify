"""Bounded in-memory conversation history and resume snapshots."""

from __future__ import annotations

import time
from collections import OrderedDict
from typing import Protocol


class ConversationHistory(Protocol):
    def snapshot(self) -> list[dict[str, str]]: ...
    def append(self, role: str, content: str) -> None: ...
    def restore(self, messages: list[dict[str, str]]) -> None: ...
    def clear(self) -> None: ...

class ConversationStore:
    def __init__(self, messages: list[dict[str, str]] | None = None, *, max_messages: int = 20) -> None:
        self._messages = [dict(item) for item in (messages or [])]
        self._max_messages = max_messages
        self._trim()

    def snapshot(self) -> list[dict[str, str]]:
        return [dict(message) for message in self._messages]

    def restore(self, messages: list[dict[str, str]]) -> None:
        self._messages = [dict(message) for message in messages]
        self._trim()

    def append(self, role: str, content: str) -> None:
        self._messages.append({"role": role, "content": content})
        self._trim()

    def clear(self) -> None:
        self._messages.clear()

    def _trim(self) -> None:
        overflow = len(self._messages) - self._max_messages
        if overflow > 0:
            del self._messages[:overflow]

    def __len__(self) -> int:
        return len(self._messages)


class ConversationResumeStore:
    """Bounded, expiring, one-time resume snapshots, separate from live sessions."""

    def __init__(self, *, limit: int = 64, ttl_seconds: float = 60.0, clock=time.monotonic) -> None:
        self._limit = limit
        self._ttl = ttl_seconds
        self._clock = clock
        self._items: OrderedDict[str, tuple[list[dict[str, str]], float]] = OrderedDict()

    def store(self, token: str, history: list[dict[str, str]]) -> None:
        self._prune()
        self._items[token] = ([dict(message) for message in history], self._clock() + self._ttl)
        while len(self._items) > self._limit:
            self._items.popitem(last=False)

    def claim(self, token: str) -> list[dict[str, str]] | None:
        self._prune()
        item = self._items.pop(token, None)
        if item is None:
            return None
        history, expiry = item
        return history if self._clock() <= expiry else None

    def discard(self, token: str) -> None:
        self._items.pop(token, None)

    def refresh(self, token: str, history: list[dict[str, str]]) -> None:
        """Update disconnect cleanup results without resurrecting a claimed token."""
        self._prune()
        item = self._items.get(token)
        if item is not None:
            self._items[token] = ([dict(message) for message in history], item[1])

    def _prune(self) -> None:
        now = self._clock()
        for token, (_, expiry) in list(self._items.items()):
            if now > expiry:
                self._items.pop(token, None)
