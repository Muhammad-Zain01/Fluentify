"""Public HTTP contracts for the learner's long-term memory."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

from app.domain.memory import MemoryCategory, MemoryKind, MemoryStatus
from app.domain.performance import Category
from app.schemas.pagination import PageQuery


class PersonalMemoryResponse(BaseModel):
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


class PersonalMemoryListQuery(PageQuery):
    """Filters and paging for GET /api/memories/personal."""

    kind: MemoryKind | None = None
    category: MemoryCategory | None = None
    status: MemoryStatus | None = None


class PersonalMemoryUpdate(BaseModel):
    """Only the fields sent change. `event_date` can be cleared with null."""

    model_config = ConfigDict(extra="forbid")

    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)] | None = None
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)] | None = (
        None
    )
    status: MemoryStatus | None = None
    event_date: date | None = None

    @model_validator(mode="after")
    def _has_changes(self):
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change.")
        for field in ("label", "value", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be empty.")
        return self


class MistakeExampleResponse(BaseModel):
    said: str
    better: str
    why: str | None = None
    seen_at: datetime


class MistakePatternResponse(BaseModel):
    id: UUID
    category: Category
    pattern_key: str
    label: str
    occurrence_count: int
    recent_examples: list[MistakeExampleResponse]
    first_seen_at: datetime
    last_seen_at: datetime


class MistakePatternListQuery(PageQuery):
    """Filters, sorting and paging for GET /api/memories/mistakes."""

    category: Category | None = None
    sort: Literal["frequent", "recent"] = "frequent"
