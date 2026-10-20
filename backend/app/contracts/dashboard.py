"""Dashboard storage boundary errors and internal records."""

from datetime import datetime
from typing import TypedDict
from uuid import UUID


class DashboardStorageError(RuntimeError):
    """Safe client-facing storage failure without SQL or connection details."""


class SessionActivity(TypedDict):
    id: UUID
    title: str | None
    started_at: datetime
    duration_seconds: int
    message_count: int
    # The session's lesson attempt, if it is a lesson or a review.
    attempt_kind: str | None
    lesson_id: str | None


class VocabularyCounts(TypedDict):
    total: int
    practising: int
    added_this_month: int
    added_last_month: int
