"""Public HTTP contracts for lessons, personal lessons and the study plan."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.domain.lessons import AttemptKind, Intensity, Situation
from app.domain.study_plan import DEFAULT_PER_DAY, MAX_PER_DAY, MIN_PER_DAY

LessonId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+){0,8}$", max_length=80)]


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StartAttemptRequest(_Request):
    kind: AttemptKind = "lesson"
    plan_item_id: UUID | None = None


class StartAttemptResponse(BaseModel):
    attempt_id: UUID
    session_id: UUID
    lesson_id: str
    kind: AttemptKind


class GenerateLessonRequest(_Request):
    lesson_ids: list[LessonId] = Field(min_length=1, max_length=3)
    minutes: Literal[10, 15, 20] = 15
    situation: Situation = "everyday"
    intensity: Intensity = "standard"


class BuildPlanRequest(_Request):
    per_day: int = Field(default=DEFAULT_PER_DAY, ge=MIN_PER_DAY, le=MAX_PER_DAY)
    start_date: date | None = None


class PlanItemUpdate(_Request):
    status: Literal["pending", "skipped"]


class TodayQuery(BaseModel):
    """The learner's local date, so days match their calendar; defaults to the server's."""

    today: date | None = None
