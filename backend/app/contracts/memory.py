"""Learner memory boundary errors and internal records."""

from datetime import date, datetime
from typing import TypedDict
from uuid import UUID

from app.domain.memory import MemoryCategory, MemoryKind, MemoryStatus
from app.domain.performance import Category


class MemoryStorageError(RuntimeError):
    """Safe client-facing storage failure without SQL or connection details."""


class MemoryNotFound(MemoryStorageError):
    pass


class PersonalMemoryRecord(TypedDict):
    id: UUID
    kind: MemoryKind
    category: MemoryCategory
    memory_key: str
    label: str
    value: str
    evidence: str | None
    status: MemoryStatus
    event_date: date | None
    manually_edited: bool
    created_at: datetime
    updated_at: datetime
    last_confirmed_at: datetime


class PersonalMemoryChanges(TypedDict, total=False):
    label: str
    value: str
    status: MemoryStatus
    event_date: date | None


class MistakeExample(TypedDict, total=False):
    said: str
    better: str
    why: str
    seen_at: str


class MistakePatternRecord(TypedDict):
    id: UUID
    category: Category
    pattern_key: str
    label: str
    occurrence_count: int
    recent_examples: list[MistakeExample]
    first_seen_at: datetime
    last_seen_at: datetime
