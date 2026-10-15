"""Immutable learner preferences and shared validation rules."""

import re
from dataclasses import dataclass
from typing import Literal

Difficulty = Literal["beginner", "intermediate", "advanced"]
DAILY_GOALS = (10, 15, 20, 30, 45, 60)
PREVIEW_TEXT_MAX = 200
VOICE_PATTERN = r"^(af|bf)_[a-z]+$"


def selectable_voice(voice: str) -> bool:
    return re.fullmatch(VOICE_PATTERN, voice) is not None


@dataclass(frozen=True)
class LearnerPreferences:
    full_name: str = ""
    daily_goal_minutes: int = 30
    difficulty: Difficulty = "intermediate"
    voice_id: str | None = None


SPEECH_SPEED_MIN = 0.5
SPEECH_SPEED_MAX = 1.5
