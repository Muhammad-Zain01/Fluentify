"""Weekly progress report records and safe boundary errors."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, TypedDict
from uuid import UUID

ReportStatus = Literal["running", "completed", "insufficient", "failed"]


class ProgressStorageError(RuntimeError):
    """Safe client-facing storage failure without SQL or connection details."""


class ReportAlreadyRunning(ProgressStorageError):
    def __init__(self, report_id: UUID) -> None:
        super().__init__("A progress report is already being generated.")
        self.report_id = report_id


@dataclass(frozen=True)
class ConversationMessage:
    """One stored message inside the report window."""

    session_id: UUID
    sequence_number: int
    role: str  # "user" | "assistant"
    content: str
    created_at: datetime
    parts: list[dict] | None = None


@dataclass(frozen=True)
class SegmentKey:
    session_id: UUID
    first_sequence: int
    last_sequence: int


class ProgressReportRecord(TypedDict):
    id: UUID
    status: ReportStatus
    period_start: datetime
    period_end: datetime
    last_message_at: datetime | None
    session_count: int
    learner_messages: int
    learner_words: int
    cefr: float | None
    display_cefr: float | None
    skills: list[dict[str, Any]]
    metrics: dict[str, Any]
    top_patterns: list[dict[str, Any]]
    summary: str | None
    format_version: int
    priorities: list[dict[str, Any]]
    level_note: str | None
    strengths: list[dict[str, Any]]
    focus_areas: list[dict[str, Any]]
    next_steps: list[str]
    model: str
    prompt_version: str
    error: str | None
    created_at: datetime
    completed_at: datetime | None


class ReportResult(TypedDict, total=False):
    """Fields written when a report finishes; everything else keeps its value."""

    status: ReportStatus
    last_message_at: datetime | None
    session_count: int
    learner_messages: int
    learner_words: int
    cefr: float | None
    display_cefr: float | None
    skills: list[dict[str, Any]]
    metrics: dict[str, Any]
    top_patterns: list[dict[str, Any]]
    summary: str | None
    priorities: list[dict[str, Any]]
    level_note: str | None
    strengths: list[dict[str, Any]]
    focus_areas: list[dict[str, Any]]
    next_steps: list[str]
    error: str | None
