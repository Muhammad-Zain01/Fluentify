"""Public HTTP contracts for weekly progress reports."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.contracts.progress import ProgressReportRecord
from app.domain.progress import CEFR_BANDS, cefr_band, cefr_progress
from app.domain.progress_coaching import PracticePriority


class CefrLevel(BaseModel):
    """A CEFR decimal explained: 4.35 → B2, 35% through, next C1."""

    value: float
    code: str
    name: str
    progress: int = Field(ge=0, le=99)
    next_code: str | None
    next_name: str | None

    @classmethod
    def of(cls, value: float | None) -> CefrLevel | None:
        if value is None:
            return None
        band = cefr_band(value)
        index = CEFR_BANDS.index(band)
        following = CEFR_BANDS[index + 1] if index + 1 < len(CEFR_BANDS) else None
        return cls(
            value=value,
            code=band.code,
            name=band.name,
            progress=cefr_progress(value),
            next_code=following.code if following else None,
            next_name=following.name if following else None,
        )


class SkillScore(BaseModel):
    key: str
    label: str
    score: float | None
    cefr: float | None
    # The skill's own CEFR level and progress through it, from `cefr`.
    level: CefrLevel | None
    change: int | None
    note: str | None

    @classmethod
    def of(cls, stored: dict[str, Any]) -> SkillScore:
        return cls(**stored, level=CefrLevel.of(stored.get("cefr")))


class ProgressReportResponse(BaseModel):
    id: UUID
    status: Literal["running", "completed", "insufficient", "failed"]
    period_start: datetime
    period_end: datetime
    last_message_at: datetime | None
    session_count: int
    learner_messages: int
    learner_words: int
    # The shown level (`display_cefr`); `measured_cefr` is this report's raw value.
    level: CefrLevel | None
    measured_cefr: float | None
    skills: list[SkillScore]
    metrics: dict[str, Any]
    top_patterns: list[dict[str, Any]]
    summary: str | None
    format_version: int
    priorities: list[PracticePriority]
    level_note: str | None
    strengths: list[dict[str, Any]]
    focus_areas: list[dict[str, Any]]
    next_steps: list[str]
    error: str | None
    created_at: datetime
    completed_at: datetime | None

    @classmethod
    def of(cls, record: ProgressReportRecord) -> ProgressReportResponse:
        return cls(
            **{
                key: value
                for key, value in record.items()
                if key not in {"cefr", "display_cefr", "model", "prompt_version", "skills"}
            },
            skills=[SkillScore.of(skill) for skill in record["skills"]],
            level=CefrLevel.of(record["display_cefr"]),
            measured_cefr=record["cefr"],
        )


class ProgressStatusResponse(BaseModel):
    """The report to show, and the one being generated, if any."""

    latest: ProgressReportResponse | None
    running: ProgressReportResponse | None
    # The newest attempt when it failed, so its error can be shown.
    failed: ProgressReportResponse | None


class RefreshResponse(BaseModel):
    """`started` is false when nothing new was said since `report` was generated."""

    started: bool
    report: ProgressReportResponse
