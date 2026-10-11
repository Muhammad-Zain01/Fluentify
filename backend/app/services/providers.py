"""Provider selection and construction.

This module is the dependency-injection seam: the voice session receives a
``VoiceDeps`` value built from these factories, and tests substitute
deterministic fakes for the same callables.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from app import settings
from app.services import llm as llm_service
from app.services import stt as stt_service
from app.services import tts as tts_service
from app.services.openrouter_tts import OpenRouterStreamingTts

ProviderConfigError = RuntimeError


def has_live_stt() -> bool:
    """Whether continuous streaming STT is available with this configuration."""
    return settings.STT_PROVIDER == "deepgram" and bool(settings.DEEPGRAM_API_KEY)


def batch_stt_available() -> bool:
    if settings.STT_PROVIDER == "deepgram":
        return bool(settings.DEEPGRAM_API_KEY)
    return stt_service.local_whisper_available()


def create_live_stt(sample_rate: int) -> stt_service.LiveStt:
    if settings.STT_PROVIDER != "deepgram":
        raise ProviderConfigError(
            "Live speech-to-text requires STT_PROVIDER=deepgram. "
            "Set it in backend/.env, or use batch recording mode."
        )
    if not settings.DEEPGRAM_API_KEY:
        raise ProviderConfigError(
            "DEEPGRAM_API_KEY is required for live speech-to-text. "
            "Add your Deepgram key to backend/.env."
        )
    return stt_service.DeepgramLiveStt(
        api_key=settings.DEEPGRAM_API_KEY,
        model=settings.DEEPGRAM_STT_MODEL,
        language=settings.DEEPGRAM_STT_LANGUAGE,
        sample_rate=sample_rate,
        endpointing_ms=settings.VOICE_ENDPOINTING_MS,
        utterance_end_ms=settings.VOICE_UTTERANCE_END_MS,
    )


def create_batch_stt() -> stt_service.BatchStt:
    if settings.STT_PROVIDER == "deepgram":
        if not settings.DEEPGRAM_API_KEY:
            raise ProviderConfigError(
                "DEEPGRAM_API_KEY is required for Deepgram speech-to-text. "
                "Add your Deepgram key to backend/.env."
            )
        return stt_service.DeepgramBatchStt(
            api_key=settings.DEEPGRAM_API_KEY,
            model=settings.DEEPGRAM_STT_MODEL,
            language=settings.DEEPGRAM_STT_LANGUAGE,
        )
    if not stt_service.local_whisper_available():
        raise ProviderConfigError(
            "Local Whisper model files are missing. Run "
            "`python scripts/download_models.py` from the backend directory, "
            "or set STT_PROVIDER=deepgram to use Deepgram."
        )
    return stt_service.get_local_whisper()


def create_streaming_tts() -> tts_service.StreamingTts:
    if settings.TTS_PROVIDER != "openrouter":
        raise ProviderConfigError("Set TTS_PROVIDER=openrouter; local TTS is disabled.")
    return OpenRouterStreamingTts(
        api_key=settings.OPENROUTER_API_KEY,
        model=settings.OPENROUTER_TTS_MODEL,
        voice=settings.OPENROUTER_TTS_VOICE,
        speed=settings.OPENROUTER_TTS_SPEED,
    )


_llm: llm_service.OpenRouterLlm | None = None


def create_llm() -> llm_service.LlmClient:
    global _llm
    if _llm is None:
        _llm = llm_service.OpenRouterLlm()
    return _llm


@dataclass
class VoiceDeps:
    """Provider factories used by one voice session."""

    create_live_stt: Callable[[int], stt_service.LiveStt] = create_live_stt
    create_batch_stt: Callable[[], stt_service.BatchStt] = create_batch_stt
    create_streaming_tts: Callable[[], tts_service.StreamingTts] = create_streaming_tts
    create_llm: Callable[[], llm_service.LlmClient] = create_llm
    live_stt_available: Callable[[], bool] = has_live_stt
    batch_stt_available: Callable[[], bool] = batch_stt_available
    extra: dict = field(default_factory=dict)


async def preload_selected_providers() -> None:
    """Load local models only when the configuration selects them.

    Cloud-only configurations must start without local Whisper/Kokoro files.
    """
    settings.validate_voice_config()
    if settings.STT_PROVIDER == "local":
        await asyncio.to_thread(stt_service.get_local_whisper)


async def shutdown_providers() -> None:
    global _llm
    llm, _llm = _llm, None
    if llm is not None:
        await llm.aclose()
