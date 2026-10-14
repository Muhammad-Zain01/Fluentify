"""Composition root for voice-provider adapters and application lifetimes."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx

from app import settings
from app.domain.settings import LearnerPreferences
from app.lib.llm.openrouter import OpenRouterLlm
from app.lib.stt import providers as stt_adapters
from app.lib.tts.kokoro_fastapi import KokoroFastApiTts, fetch_voice_ids
from app.services import llm as llm_service
from app.services import stt as stt_service
from app.services import tts as tts_service

ProviderConfigError = RuntimeError


def has_live_stt() -> bool:
    return settings.STT_PROVIDER == "deepgram" and bool(settings.DEEPGRAM_API_KEY)


def batch_stt_available() -> bool:
    return bool(settings.DEEPGRAM_API_KEY) if settings.STT_PROVIDER == "deepgram" else stt_adapters.local_whisper_available()


def create_live_stt(sample_rate: int) -> stt_service.LiveStt:
    if settings.STT_PROVIDER != "deepgram":
        raise ProviderConfigError("Live speech-to-text requires STT_PROVIDER=deepgram. Set it in backend/.env, or use batch recording mode.")
    if not settings.DEEPGRAM_API_KEY:
        raise ProviderConfigError("DEEPGRAM_API_KEY is required for live speech-to-text. Add it to backend/.env.")
    return stt_adapters.DeepgramLiveStt(
        api_key=settings.DEEPGRAM_API_KEY, model=settings.DEEPGRAM_STT_MODEL,
        language=settings.DEEPGRAM_STT_LANGUAGE, sample_rate=sample_rate,
        endpointing_ms=settings.VOICE_ENDPOINTING_MS,
        utterance_end_ms=settings.VOICE_UTTERANCE_END_MS,
    )


def create_batch_stt() -> stt_service.BatchStt:
    if settings.STT_PROVIDER == "deepgram":
        if not settings.DEEPGRAM_API_KEY:
            raise ProviderConfigError("DEEPGRAM_API_KEY is required for Deepgram transcription. Add it to backend/.env.")
        return stt_adapters.DeepgramBatchStt(api_key=settings.DEEPGRAM_API_KEY,
            model=settings.DEEPGRAM_STT_MODEL, language=settings.DEEPGRAM_STT_LANGUAGE)
    if not stt_adapters.local_whisper_available():
        raise ProviderConfigError("Local Whisper model files are missing. Run `python scripts/download_models.py` from backend, or set STT_PROVIDER=deepgram.")
    return stt_adapters.get_local_whisper()


def create_streaming_tts(*, client: httpx.AsyncClient | None = None,
                         voice: str | None = None) -> tts_service.StreamingTts:
    if settings.TTS_PROVIDER != "kokoro_fastapi":
        raise ProviderConfigError("Only local Kokoro-FastAPI speech is supported. Set TTS_PROVIDER=kokoro_fastapi; no paid TTS fallback is configured.")
    return KokoroFastApiTts(base_url=settings.KOKORO_BASE_URL, model=settings.KOKORO_MODEL,
                            voice=voice if voice is not None else settings.KOKORO_VOICE, speed=settings.KOKORO_SPEED,
                            client=client)


def create_llm() -> llm_service.LlmClient:
    return OpenRouterLlm()


@dataclass
class VoiceDeps:
    """Provider factories used by a session; tests can supply deterministic fakes."""
    create_live_stt: Callable[[int], stt_service.LiveStt] = create_live_stt
    create_batch_stt: Callable[[], stt_service.BatchStt] = create_batch_stt
    create_streaming_tts: Callable[[], tts_service.StreamingTts] = create_streaming_tts
    create_llm: Callable[[], llm_service.LlmClient] = create_llm
    live_stt_available: Callable[[], bool] = has_live_stt
    batch_stt_available: Callable[[], bool] = batch_stt_available
    extra: dict = field(default_factory=dict)
    settings_snapshot: Callable[[], LearnerPreferences] | None = None
    create_tts_for_voice: Callable[[str], tts_service.StreamingTts] | None = None


class VoiceProviderRuntime:
    """Application-owned shared clients; sessions receive bound provider factories."""

    def __init__(self) -> None:
        self._llm = OpenRouterLlm()
        self._tts_http: httpx.AsyncClient | None = None

    def dependencies(self, settings_snapshot: Callable[[], LearnerPreferences] | None = None) -> VoiceDeps:
        return VoiceDeps(create_llm=lambda: self._llm,
                         create_streaming_tts=self.create_streaming_tts,
                         settings_snapshot=settings_snapshot,
                         create_tts_for_voice=self.create_tts_for_voice)

    def create_streaming_tts(self) -> tts_service.StreamingTts:
        return create_streaming_tts(client=self._tts_http)

    def create_tts_for_voice(self, voice: str) -> tts_service.StreamingTts:
        return create_streaming_tts(client=self._tts_http, voice=voice)

    async def available_voice_ids(self) -> list[str]:
        client = self._tts_http
        if client is None:
            raise tts_service.TtsConnectionError("The speech service has not started.")
        return await fetch_voice_ids(client, settings.KOKORO_BASE_URL)

    async def start(self) -> None:
        settings.validate_voice_config()
        try:
            if settings.STT_PROVIDER == "local":
                await asyncio.to_thread(stt_adapters.get_local_whisper)
            self._tts_http = httpx.AsyncClient(
                timeout=httpx.Timeout(90, connect=3),
                limits=httpx.Limits(max_connections=16, max_keepalive_connections=8),
            )
            adapter = self.create_streaming_tts()
            try:
                async with asyncio.timeout(settings.VOICE_TTS_READY_TIMEOUT_SECONDS):
                    await adapter.connect()
            finally:
                await adapter.close()
        except BaseException:
            await self.close()
            raise

    async def close(self) -> None:
        try:
            await self._llm.aclose()
        finally:
            client, self._tts_http = self._tts_http, None
            if client is not None:
                await client.aclose()
