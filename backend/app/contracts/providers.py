"""Factories supplied by application wiring; no concrete provider defaults."""

from collections.abc import Callable
from dataclasses import dataclass

from app.contracts.llm import LlmClient
from app.contracts.stt import BatchStt
from app.contracts.tts import StreamingTts
from app.domain.settings import LearnerPreferences


class ProviderConfigError(RuntimeError):
    """A requested provider capability is not configured."""


@dataclass(frozen=True, kw_only=True)
class VoiceProviders:
    create_batch_stt: Callable[[], BatchStt]
    create_streaming_tts: Callable[[], StreamingTts]
    create_llm: Callable[[], LlmClient]
    batch_stt_available: Callable[[], bool]
    settings_snapshot: Callable[[], LearnerPreferences] | None = None
    create_tts_for_voice: Callable[[str], StreamingTts] | None = None
    # Changes whenever the speech provider, model or cloud voice changes, so a
    # session knows its open speech adapter is out of date.
    speech_identity: Callable[[], str] | None = None
