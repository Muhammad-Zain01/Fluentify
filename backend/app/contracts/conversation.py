"""Internal conversation records shared by buffering and durable persistence."""

from datetime import datetime
from typing import Any, Literal, NotRequired, Protocol, TypedDict
from uuid import UUID


class HistoryMessage(TypedDict):
    role: str
    content: str
    parts: NotRequired[list[dict[str, Any]]]


class SessionRecord(TypedDict):
    id: UUID
    title: str | None
    summary: str | None
    status: Literal["active", "completed"]
    created_at: datetime
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int
    message_count: int
    lesson_id: str | None
    # Latest evaluated scores (grammar, vocabulary, fluency), or None before any evaluation.
    scores: dict[str, int | None] | None


class ConversationHistory(Protocol):
    def snapshot(self) -> list[HistoryMessage]: ...
    def append(self, role: str, content: str) -> None: ...
    async def commit(
        self,
        role: str,
        content: str,
        *,
        persisted_content: str | None = None,
        parts: list[dict[str, Any]] | None = None,
    ) -> None: ...
    def restore(self, messages: list[HistoryMessage]) -> None: ...
    def clear(self) -> None: ...
