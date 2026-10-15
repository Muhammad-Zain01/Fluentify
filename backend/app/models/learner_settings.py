"""One durable settings record for the current single-learner application."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.lib.orm import Base


class LearnerSettings(Base):
    __tablename__ = "learner_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_learner_settings_singleton"),
        CheckConstraint("full_name = btrim(full_name)", name="ck_learner_settings_name_trimmed"),
        CheckConstraint(
            "daily_goal_minutes IN (10, 15, 20, 30, 45, 60)", name="ck_learner_settings_daily_goal"
        ),
        CheckConstraint(
            "difficulty IN ('beginner', 'intermediate', 'advanced')", name="ck_learner_settings_difficulty"
        ),
        CheckConstraint(
            "voice_id IS NULL OR voice_id ~ '^(af|bf)_[a-z]+$'", name="ck_learner_settings_voice"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False, server_default=text("1"))
    full_name: Mapped[str] = mapped_column(String(60), nullable=False, server_default=text("''"))
    daily_goal_minutes: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("30"))
    difficulty: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'intermediate'"))
    voice_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
