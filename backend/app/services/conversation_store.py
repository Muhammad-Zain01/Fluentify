"""Bounded in-memory conversation history and resume snapshots."""

from __future__ import annotations

import time
import asyncio
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol


class ConversationHistory(Protocol):
    def snapshot(self) -> list[dict[str, str]]: ...
    def append(self, role: str, content: str) -> None: ...
    async def commit(self, role: str, content: str, *, persisted_content: str | None = None) -> None: ...
    def restore(self, messages: list[dict[str, str]]) -> None: ...
    def clear(self) -> None: ...

class ConversationStore:
    def __init__(self, messages: list[dict[str, str]] | None = None, *, max_messages: int = 20,
                 persist_message: Callable[[str, str], Awaitable[None]] | None = None) -> None:
        self._messages = [dict(item) for item in (messages or [])]
        self._max_messages = max_messages
        self._persist_message = persist_message
        self._commit_lock = asyncio.Lock()
        self._trim()

    def snapshot(self) -> list[dict[str, str]]:
        return [dict(message) for message in self._messages]

    def restore(self, messages: list[dict[str, str]]) -> None:
        self._messages = [dict(message) for message in messages]
        self._trim()

    def append(self, role: str, content: str) -> None:
        self._messages.append({"role": role, "content": content})
        self._trim()

    async def commit(self, role: str, content: str, *, persisted_content: str | None = None) -> None:
        async with self._commit_lock:
            if self._persist_message is not None:
                await self._persist_message(role, content if persisted_content is None else persisted_content)
            self.append(role, content)

    def clear(self) -> None:
        self._messages.clear()

    def _trim(self) -> None:
        overflow = len(self._messages) - self._max_messages
        if overflow > 0:
            del self._messages[:overflow]

    def __len__(self) -> int:
        return len(self._messages)


@dataclass
class ResumeSnapshot:
    history: list[dict[str, str]]
    expires_at: float
    database_session_id: str | None = None


class ConversationResumeStore:
    """Bounded, expiring, one-time resume snapshots, separate from live sessions."""

    def __init__(self, *, limit: int = 64, ttl_seconds: float = 60.0, clock=time.monotonic) -> None:
        self._limit = limit
        self._ttl = ttl_seconds
        self._clock = clock
        self._items: OrderedDict[str, ResumeSnapshot] = OrderedDict()

    def store(self, token: str, history: list[dict[str, str]], *, database_session_id: str | None = None) -> None:
        self._prune()
        self._items[token] = ResumeSnapshot([dict(message) for message in history],
                                           self._clock() + self._ttl, database_session_id)
        while len(self._items) > self._limit:
            self._items.popitem(last=False)

    def claim(self, token: str) -> list[dict[str, str]] | None:
        item = self.claim_snapshot(token)
        return item.history if item is not None else None

    def claim_snapshot(self, token: str) -> ResumeSnapshot | None:
        self._prune()
        item = self._items.pop(token, None)
        if item is None:
            return None
        return item if self._clock() <= item.expires_at else None

    def discard(self, token: str) -> None:
        self._items.pop(token, None)

    def refresh(self, token: str, history: list[dict[str, str]]) -> None:
        """Update disconnect cleanup results without resurrecting a claimed token."""
        self._prune()
        item = self._items.get(token)
        if item is not None:
            item.history = [dict(message) for message in history]

    def _prune(self) -> None:
        now = self._clock()
        for token, item in list(self._items.items()):
            if now > item.expires_at:
                self._items.pop(token, None)
