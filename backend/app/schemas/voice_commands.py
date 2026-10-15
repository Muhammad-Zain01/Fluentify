"""Decode client commands and validate capture and preference wire values."""

import json
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

from app.domain.settings import SPEECH_SPEED_MAX, SPEECH_SPEED_MIN


class ClientCommand(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)
    type: str


def decode_command(raw: str) -> dict:
    return ClientCommand.model_validate(json.loads(raw)).model_dump()


class CaptureStartCommand(BaseModel):
    model_config = ConfigDict(extra="ignore")
    capture_id: str
    mode: Literal["live", "batch"] = "live"
    mime_type: str | None = None

    @field_validator("capture_id", mode="before")
    @classmethod
    def valid_capture_id(cls, value):
        if not isinstance(value, str):
            raise ValueError("capture_id must be a UUID string")
        UUID(value)
        return value

    @field_validator("mode", mode="before")
    @classmethod
    def default_mode(cls, value):
        return value or "live"

    @field_validator("mime_type", mode="before")
    @classmethod
    def safe_mime_type(cls, value):
        if not isinstance(value, str) or len(value) > 100:
            return None
        if not re.fullmatch(r"[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+", value.split(";")[0].strip()):
            return None
        return value


def speech_speed(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not SPEECH_SPEED_MIN <= value <= SPEECH_SPEED_MAX:
        return None
    return float(value)
