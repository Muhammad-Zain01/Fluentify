"""Dashboard storage boundary errors and internal records."""

from datetime import datetime
from typing import TypedDict


class DashboardStorageError(RuntimeError):
    """Safe client-facing storage failure without SQL or connection details."""


class SessionActivity(TypedDict):
    started_at: datetime
    duration_seconds: int
    # The session's lesson attempt kind, if it is a lesson or a review.
    attempt_kind: str | None


class VocabularyCounts(TypedDict):
    total: int
    practising: int
    added_this_month: int
    added_last_month: int
