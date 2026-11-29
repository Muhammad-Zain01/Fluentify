"""The one row of provider and model choices. API keys are never stored here."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.lib.orm import Base


class AiSettings(Base):
    __tablename__ = "ai_settings"
    __table_args__ = (CheckConstraint("id = 1", name="ck_ai_settings_single_row"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    llm_provider: Mapped[str] = mapped_column(String(16))
    chat_model: Mapped[str] = mapped_column(String(120))
    helper_model: Mapped[str] = mapped_column(String(120))
    stt_provider: Mapped[str] = mapped_column(String(16))
    stt_model: Mapped[str] = mapped_column(String(120))
    tts_provider: Mapped[str] = mapped_column(String(16))
    tts_model: Mapped[str] = mapped_column(String(120))
    tts_voice: Mapped[str] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
