"""Internal learner settings changes and voice-provider boundary."""

from typing import Protocol, TypedDict

from app.contracts.tts import StreamingTts
from app.domain.settings import Difficulty


class SettingsError(RuntimeError):
    """A safe settings operation failure."""


class InvalidVoice(SettingsError):
    pass


class SettingsChanges(TypedDict, total=False):
    full_name: str
    daily_goal_minutes: int
    difficulty: Difficulty
    voice_id: str


class SettingsVoiceProvider(Protocol):
    async def available_voice_ids(self) -> list[str]: ...
    def create_tts_for_voice(self, voice: str) -> StreamingTts: ...
