"""Weekly progress reports and the per-segment analyses they are built from."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.lib.orm import Base


class ProgressReport(Base):
    __tablename__ = "progress_reports"
    __table_args__ = (
        CheckConstraint("format_version IN (1, 2)", name="ck_progress_reports_format_version"),
        CheckConstraint("jsonb_typeof(priorities) = 'array'", name="ck_progress_reports_priorities"),
        CheckConstraint(
            "status IN ('running', 'completed', 'insufficient', 'failed')", name="ck_progress_reports_status"
        ),
        CheckConstraint("cefr IS NULL OR cefr BETWEEN 1 AND 6.99", name="ck_progress_reports_cefr"),
        CheckConstraint(
            "display_cefr IS NULL OR display_cefr BETWEEN 1 AND 6.99", name="ck_progress_reports_display_cefr"
        ),
        Index("ix_progress_reports_status_completed", "status", text("completed_at DESC")),
        # At most one report generates at a time.
        Index(
            "uq_progress_reports_running", "status", unique=True, postgresql_where=text("status = 'running'")
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    status: Mapped[str] = mapped_column(String(16))
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Newest learner message included; an unchanged value means nothing new to assess.
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    session_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    learner_messages: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    learner_words: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    cefr: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    display_cefr: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    # [{"key", "label", "score", "cefr", "change", "note"}, ...]
    skills: Mapped[list[dict]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    metrics: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    top_patterns: Mapped[list[dict]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    summary: Mapped[str | None] = mapped_column(Text)
    format_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    priorities: Mapped[list[dict]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    # Historical version-1 narrative. New reports use summary and priorities.
    level_note: Mapped[str | None] = mapped_column(Text)
    strengths: Mapped[list[dict]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    focus_areas: Mapped[list[dict]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    next_steps: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    model: Mapped[str] = mapped_column(String(120))
    prompt_version: Mapped[str] = mapped_column(String(32))
    error: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProgressSegmentAnalysis(Base):
    """Cache: one verified LLM analysis of a run of messages in one session."""

    __tablename__ = "progress_segment_analyses"
    __table_args__ = (
        CheckConstraint("first_sequence <= last_sequence", name="ck_progress_segments_range"),
        Index(
            "uq_progress_segments_key",
            "session_id",
            "first_sequence",
            "last_sequence",
            "prompt_version",
            "model",
            unique=True,
        ),
        Index("ix_progress_segments_created_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"))
    first_sequence: Mapped[int] = mapped_column(Integer)
    last_sequence: Mapped[int] = mapped_column(Integer)
    prompt_version: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(120))
    learner_words: Mapped[int] = mapped_column(Integer)
    analysis: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
