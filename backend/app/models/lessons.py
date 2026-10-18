"""Lessons, lesson attempts, spaced reviews and study plans.

Library lessons live in `seeds/lessons/` and are referenced by id; only
generated lessons are stored (`custom_lessons`). An attempt is one lesson run
inside one ordinary voice session, so deleting the session deletes the
attempt and its evidence. Reviews and plans outlive sessions.
"""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.lib.orm import Base


class CustomLesson(Base):
    __tablename__ = "custom_lessons"
    __table_args__ = (CheckConstraint("id ~ '^for-you-[a-z0-9-]{1,72}$'", name="ck_custom_lessons_id"),)

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    # A validated `LessonSpec`.
    spec: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LessonAttempt(Base):
    __tablename__ = "lesson_attempts"
    __table_args__ = (
        CheckConstraint("kind IN ('lesson', 'review')", name="ck_lesson_attempts_kind"),
        CheckConstraint("status IN ('active', 'completed', 'left')", name="ck_lesson_attempts_status"),
        Index("uq_lesson_attempts_session", "session_id", unique=True),
        Index("ix_lesson_attempts_lesson", "lesson_id", text("started_at DESC")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    lesson_id: Mapped[str] = mapped_column(String(80))
    session_id: Mapped[UUID] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16), server_default=text("'lesson'"))
    plan_item_id: Mapped[UUID | None] = mapped_column(ForeignKey("study_plan_items.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'active'"))
    phase: Mapped[str] = mapped_column(String(32))
    # The lesson's mistake patterns: correction cards for these are practice, not new mistakes.
    target_patterns: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    # `LessonProgress` and the latest `lesson.state` summary.
    state: Mapped[dict] = mapped_column(JSONB)
    result: Mapped[dict] = mapped_column(JSONB)
    percent: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LessonEvidence(Base):
    """One assessed learner message: what was practised and how it went."""

    __tablename__ = "lesson_evidence"
    __table_args__ = (Index("ix_lesson_evidence_attempt", "attempt_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("lesson_attempts.id", ondelete="CASCADE"))
    phase: Mapped[str] = mapped_column(String(32))
    required_uses: Mapped[int] = mapped_column(Integer)
    correct: Mapped[int] = mapped_column(Integer)
    hint_level: Mapped[int | None] = mapped_column(Integer)
    trigger_level: Mapped[int] = mapped_column(Integer)
    self_repaired: Mapped[bool] = mapped_column(server_default=text("false"))
    new_sentence: Mapped[bool] = mapped_column(server_default=text("false"))
    # The full assessment (errors, expressions, goals) for later analysis.
    payload: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LessonReview(Base):
    """The spaced-review schedule of one completed lesson."""

    __tablename__ = "lesson_reviews"
    __table_args__ = (CheckConstraint("stage >= 1", name="ck_lesson_reviews_stage"),)

    lesson_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    stage: Mapped[int] = mapped_column(Integer)
    # Null once mastered.
    next_review_on: Mapped[date | None] = mapped_column(Date)
    last_result: Mapped[str | None] = mapped_column(String(16))
    # Dates on which a review was taken, oldest first.
    history: Mapped[list[dict]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StudyPlan(Base):
    __tablename__ = "study_plans"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'replaced')", name="ck_study_plans_status"),
        CheckConstraint("per_day BETWEEN 3 AND 7", name="ck_study_plans_per_day"),
        Index("uq_study_plans_active", "status", unique=True, postgresql_where=text("status = 'active'")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    start_date: Mapped[date] = mapped_column(Date)
    days: Mapped[int] = mapped_column(Integer)
    per_day: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), server_default=text("'active'"))
    # The needs the plan was built from, for the plan summary.
    needs: Mapped[list[dict]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StudyPlanItem(Base):
    __tablename__ = "study_plan_items"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'done', 'skipped')", name="ck_study_plan_items_status"),
        Index("uq_study_plan_items_position", "plan_id", "position", unique=True),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("study_plans.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    lesson_id: Mapped[str] = mapped_column(String(80))
    planned_day: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), server_default=text("'pending'"))
    completed_on: Mapped[date | None] = mapped_column(Date)
