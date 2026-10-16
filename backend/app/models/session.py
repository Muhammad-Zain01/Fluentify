"""Persistent conversation session."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.lib.orm import Base


class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'completed')", name="ck_sessions_status"),
        CheckConstraint("duration_seconds >= 0", name="ck_sessions_duration_nonnegative"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    title: Mapped[str | None] = mapped_column(Text)
    # One line about the conversation, written with the generated title.
    summary: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    # {"current": snapshot, "previous": snapshot | null}; see app.domain.performance.
    performance: Mapped[dict | None] = mapped_column(JSONB)
    # Live vocabulary suggestions; see app.domain.vocabulary_suggestions.SuggestionState.
    vocabulary: Mapped[dict | None] = mapped_column(JSONB)
