"""Settings HTTP contract: frontend aliases, strict partial updates, and previews."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.settings import DAILY_GOALS, PREVIEW_TEXT_MAX, VOICE_PATTERN, Difficulty


class SettingsResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True, frozen=True)

    full_name: str = Field(alias="fullName")
    daily_goal_minutes: int = Field(alias="dailyGoal")
    difficulty: Difficulty
    voice_id: str = Field(alias="voice")


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    full_name: str | None = Field(default=None, alias="fullName", max_length=60)
    daily_goal_minutes: int | None = Field(default=None, alias="dailyGoal")
    difficulty: Difficulty | None = None
    voice_id: str | None = Field(default=None, alias="voice", max_length=64, pattern=VOICE_PATTERN)

    @field_validator("full_name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("daily_goal_minutes")
    @classmethod
    def daily_goal(cls, value):
        if value is not None and value not in DAILY_GOALS:
            raise ValueError(f"Daily goal must be one of {DAILY_GOALS} minutes.")
        return value

    @model_validator(mode="after")
    def submitted_fields(self):
        if not self.model_fields_set:
            raise ValueError("Submit at least one setting.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Settings cannot be null. Use an empty name to clear it.")
        return self


class VoicePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    voice: str = Field(max_length=64, pattern=VOICE_PATTERN)
    text: str = Field(min_length=1, max_length=PREVIEW_TEXT_MAX)

    @field_validator("text", mode="before")
    @classmethod
    def trim_text(cls, value):
        return value.strip() if isinstance(value, str) else value


class VoiceOption(BaseModel):
    id: str
    name: str
    accent: Literal["american", "british"]


class VoicesResponse(BaseModel):
    voices: list[VoiceOption]
