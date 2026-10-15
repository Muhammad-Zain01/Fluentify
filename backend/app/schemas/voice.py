"""HTTP voice and conversation request/response contracts."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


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


class SessionSummary(BaseModel):
    id: UUID
    title: str | None
    status: str
    created_at: datetime
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int
    message_count: int
