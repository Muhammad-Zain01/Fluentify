"""Lesson storage boundary errors and internal records."""

from datetime import date, datetime
from typing import Any, TypedDict
from uuid import UUID


class LessonStorageError(RuntimeError):
    """Safe client-facing storage failure without SQL or connection details."""


class LessonNotFound(LessonStorageError):
    pass


class AttemptRecord(TypedDict):
    id: UUID
    lesson_id: str
    session_id: UUID
    kind: str
    plan_item_id: UUID | None
    status: str
    phase: str
    target_patterns: list[str]
    state: dict[str, Any]
    result: dict[str, Any]
    percent: int
    started_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class ReviewRecord(TypedDict):
    lesson_id: str
    stage: int
    next_review_on: date | None
    last_result: str | None
    history: list[dict[str, Any]]


class LessonTotals(TypedDict):
    attempts: int
    completed: int
    best: int


class PlanItemRecord(TypedDict):
    id: UUID
    position: int
    lesson_id: str
    planned_day: int
    status: str
    completed_on: date | None


class PlanRecord(TypedDict):
    id: UUID
    start_date: date
    days: int
    per_day: int
    needs: list[dict[str, Any]]
    created_at: datetime
    items: list[PlanItemRecord]


class NewPlanItem(TypedDict):
    position: int
    lesson_id: str
    planned_day: int


class EvidenceRow(TypedDict):
    phase: str
    required_uses: int
    correct: int
    hint_level: int | None
    trigger_level: int
    self_repaired: bool
    new_sentence: bool
    payload: dict[str, Any]


class ReviewUpdate(TypedDict):
    """The review schedule to store when an attempt completes."""

    stage: int
    next_review_on: date | None
    result: str  # "learned", "passed" or "failed"
    reviewed_on: date
