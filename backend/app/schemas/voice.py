"""HTTP voice and conversation request/response contracts."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.domain.sessions import TITLE_MAX_CHARS, clean_title


class SegmentResponse(BaseModel):
    start: float
    end: float
    text: str


class TranscriptionResponse(BaseModel):
    text: str
    segments: list[SegmentResponse]


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class CreateSessionRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class RenameSessionRequest(BaseModel):
    title: str = Field(max_length=200)

    @field_validator("title")
    @classmethod
    def _clean(cls, value: str) -> str:
        # Reject rather than clip what the learner typed.
        if len(" ".join(value.split())) > TITLE_MAX_CHARS:
            raise ValueError(f"Keep the title to {TITLE_MAX_CHARS} characters or fewer.")
        cleaned = clean_title(value)
        if cleaned is None:
            raise ValueError("Enter a title for this conversation.")
        return cleaned


class SessionSummary(BaseModel):
    id: UUID
    title: str | None
    summary: str | None
    status: str
    created_at: datetime
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int
    message_count: int
    lesson_id: str | None = None
    scores: dict[str, int | None] | None = None
