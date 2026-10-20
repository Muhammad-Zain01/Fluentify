"""Dashboard HTTP contracts: one response with every dashboard section."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel

from app.contracts.progress import ProgressReportRecord
from app.schemas.progress import CefrLevel, SkillScore

PracticeKind = Literal["conversation", "lesson", "review"]


class Learner(BaseModel):
    name: str
    daily_goal_minutes: int


class ResumeLesson(BaseModel):
    session_id: str
    percent: int


class TodayItem(BaseModel):
    kind: Literal["new", "review"]
    lesson_id: str
    title: str
    family: str
    minutes: int
    item_id: str | None
    status: Literal["pending", "done", "skipped"]
    review_stage: int | None
    overdue: bool
    # Set when this new lesson is already under way.
    resume: ResumeLesson | None


class Today(BaseModel):
    date: str
    seconds: int
    goal_minutes: int
    streak_days: int
    items: list[TodayItem]
    has_plan: bool
    plan_day: int | None
    plan_days: int | None


class PracticeDay(BaseModel):
    date: str
    conversation: int
    lesson: int
    review: int


class Practice(BaseModel):
    weeks: int
    last_7_days_seconds: int
    previous_7_days_seconds: int
    # Every day of the shown weeks, oldest first, with seconds per kind.
    days: list[PracticeDay]


class Level(BaseModel):
    """The latest completed report's level, with the one before it for comparison."""

    report_id: UUID
    completed_at: datetime | None
    current: CefrLevel
    previous: CefrLevel | None
    skills: list[SkillScore]

    @classmethod
    def of(cls, reports: list[ProgressReportRecord]) -> Level | None:
        latest, previous = (reports + [None, None])[:2]
        current = CefrLevel.of(latest["display_cefr"]) if latest else None
        if latest is None or current is None:
            return None
        return cls(
            report_id=latest["id"],
            completed_at=latest["completed_at"],
            current=current,
            previous=CefrLevel.of(previous["display_cefr"]) if previous else None,
            skills=[SkillScore.of(skill) for skill in latest["skills"]],
        )


class Lessons(BaseModel):
    completed: int
    in_progress: int
    mastered: int
    reviews_due: int


class Vocabulary(BaseModel):
    total: int
    practising: int
    added_this_month: int
    added_last_month: int


class MistakeExample(BaseModel):
    said: str
    better: str


class FocusArea(BaseModel):
    pattern_key: str
    label: str
    category: str
    count: int
    last_seen_at: datetime
    example: MistakeExample | None
    # The library lesson that practises this pattern, if there is one.
    lesson_id: str | None


class RecentSession(BaseModel):
    id: UUID
    title: str | None
    kind: PracticeKind
    lesson_id: str | None
    seconds: int
    started_at: datetime


class Credits(BaseModel):
    remaining: float | None
    used: float | None
    error: str | None


class DashboardResponse(BaseModel):
    as_of: datetime
    learner: Learner
    today: Today
    practice: Practice
    level: Level | None
    lessons: Lessons
    vocabulary: Vocabulary
    focus_areas: list[FocusArea]
    recent_sessions: list[RecentSession]
    credits: Credits

    @classmethod
    def of(cls, overview: dict[str, Any]) -> DashboardResponse:
        reports = overview.pop("reports")
        return cls.model_validate({**overview, "level": Level.of(reports)})
