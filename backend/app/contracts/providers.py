"""Factories supplied by application wiring; no concrete provider defaults."""

from collections.abc import Callable
from dataclasses import dataclass

from app.contracts.llm import LlmClient
from app.contracts.stt import BatchStt, LiveStt
from app.contracts.tts import StreamingTts
from app.domain.settings import LearnerPreferences


class ProviderConfigError(RuntimeError):
    """A requested provider capability is not configured."""


@dataclass(frozen=True, kw_only=True)
class VoiceProviders:
    create_live_stt: Callable[[int], LiveStt]
    create_batch_stt: Callable[[], BatchStt]
    create_streaming_tts: Callable[[], StreamingTts]
    create_llm: Callable[[], LlmClient]
    live_stt_available: Callable[[], bool]
    batch_stt_available: Callable[[], bool]
    settings_snapshot: Callable[[], LearnerPreferences] | None = None
    create_tts_for_voice: Callable[[str], StreamingTts] | None = None
