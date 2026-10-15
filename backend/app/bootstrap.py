"""Composition root for voice-provider adapters and application lifetimes."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable
from contextlib import AsyncExitStack, asynccontextmanager

import httpx
from fastapi import FastAPI

from app import settings
from app.contracts import llm as llm_service
from app.contracts import stt as stt_service
from app.contracts import tts as tts_service
from app.contracts.providers import ProviderConfigError, VoiceProviders
from app.domain.settings import LearnerPreferences
from app.lib.database import engine, session_factory
from app.lib.llm.openrouter import OpenRouterLlm
from app.lib.llm.openrouter_usage import OpenRouterUsageClient
from app.lib.logger import app_logger
from app.lib.stt import providers as stt_adapters
from app.lib.tasks import TaskSupervisor
from app.lib.tts.kokoro_fastapi import KokoroFastApiTts, fetch_voice_ids
from app.repositories.memory import MemoryRepository
from app.repositories.progress import ProgressRepository
from app.repositories.sessions import SessionRepository
from app.repositories.settings import SettingsRepository
from app.repositories.vocabulary import VocabularyRepository
from app.services.progress.analyser import SegmentAnalyser
from app.services.progress.pipeline import PROMPT_VERSION as PROGRESS_PROMPT_VERSION
from app.services.progress.pipeline import ProgressReportService
from app.services.progress.writer import ReportWriter
from app.services.settings import SettingsService
from app.services.vocabulary.definer import VocabularyDefiner
from app.services.vocabulary.service import VocabularyService
from app.services.voice.registry import SessionRegistry
from app.services.voice.speech import SpeechService


def has_live_stt() -> bool:
    return settings.STT_PROVIDER == "deepgram" and bool(settings.DEEPGRAM_API_KEY)


def batch_stt_available() -> bool:
    if settings.STT_PROVIDER == "deepgram":
        return bool(settings.DEEPGRAM_API_KEY)
    if settings.STT_PROVIDER == "parakeet":
        return stt_adapters.parakeet_mlx_available()
    return stt_adapters.local_whisper_available()


def create_live_stt(sample_rate: int) -> stt_service.LiveStt:
    if settings.STT_PROVIDER != "deepgram":
        raise ProviderConfigError(
            "Live speech-to-text requires STT_PROVIDER=deepgram. Set it in backend/.env, or use batch recording mode."
        )
    if not settings.DEEPGRAM_API_KEY:
        raise ProviderConfigError(
            "DEEPGRAM_API_KEY is required for live speech-to-text. Add it to backend/.env."
        )
    return stt_adapters.DeepgramLiveStt(
        api_key=settings.DEEPGRAM_API_KEY,
        model=settings.DEEPGRAM_STT_MODEL,
        language=settings.DEEPGRAM_STT_LANGUAGE,
        sample_rate=sample_rate,
        endpointing_ms=settings.VOICE_ENDPOINTING_MS,
        utterance_end_ms=settings.VOICE_UTTERANCE_END_MS,
    )


class VoiceProviderRuntime:
    """Application-owned shared clients; sessions receive bound provider factories."""

    def __init__(self) -> None:
        self._llm = OpenRouterLlm()
        self._local_stt: stt_service.BatchStt | None = None
        self._tts_http: httpx.AsyncClient | None = None

    def dependencies(
        self, settings_snapshot: Callable[[], LearnerPreferences] | None = None
    ) -> VoiceProviders:
        return VoiceProviders(
            create_live_stt=create_live_stt,
            create_batch_stt=self.create_batch_stt,
            live_stt_available=has_live_stt,
            batch_stt_available=batch_stt_available,
            create_llm=lambda: self._llm,
            create_streaming_tts=self.create_streaming_tts,
            settings_snapshot=settings_snapshot,
            create_tts_for_voice=self.create_tts_for_voice,
        )

    def create_batch_stt(self) -> stt_service.BatchStt:
        if settings.STT_PROVIDER in ("local", "parakeet"):
            if self._local_stt is None:
                raise ProviderConfigError("The local transcriber has not started.")
            return self._local_stt
        if not settings.DEEPGRAM_API_KEY:
            raise ProviderConfigError("DEEPGRAM_API_KEY is required for Deepgram transcription.")
        return stt_adapters.DeepgramBatchStt(
            api_key=settings.DEEPGRAM_API_KEY,
            model=settings.DEEPGRAM_STT_MODEL,
            language=settings.DEEPGRAM_STT_LANGUAGE,
        )

    def create_llm(self) -> llm_service.LlmClient:
        return self._llm

    def create_streaming_tts(self) -> tts_service.StreamingTts:
        return self.create_tts_for_voice(settings.KOKORO_VOICE)

    def create_tts_for_voice(self, voice: str) -> tts_service.StreamingTts:
        if settings.TTS_PROVIDER != "kokoro_fastapi":
            raise ProviderConfigError("Only local Kokoro-FastAPI speech is supported.")
        if self._tts_http is None:
            raise tts_service.TtsConnectionError("The speech service has not started.")
        return KokoroFastApiTts(
            base_url=settings.KOKORO_BASE_URL,
            model=settings.KOKORO_MODEL,
            voice=voice,
            speed=settings.KOKORO_SPEED,
            client=self._tts_http,
        )

    async def available_voice_ids(self) -> list[str]:
        client = self._tts_http
        if client is None:
            raise tts_service.TtsConnectionError("The speech service has not started.")
        return await fetch_voice_ids(client, settings.KOKORO_BASE_URL)

    async def start(self) -> None:
        settings.validate_voice_config()
        try:
            if settings.STT_PROVIDER == "local":
                self._local_stt = await asyncio.to_thread(stt_adapters.LocalWhisperStt)
            elif settings.STT_PROVIDER == "parakeet":
                self._local_stt = await asyncio.to_thread(stt_adapters.ParakeetMlxStt)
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
        self._local_stt = None
        try:
            await self._llm.aclose()
        finally:
            client, self._tts_http = self._tts_http, None
            if client is not None:
                await client.aclose()


def create_progress_service(
    llm: llm_service.LlmClient, vocabulary: VocabularyRepository, tasks: TaskSupervisor
) -> ProgressReportService:
    store = ProgressRepository(session_factory)
    model, timeout = settings.PROGRESS_REPORT_MODEL, settings.PROGRESS_REPORT_TIMEOUT_SECONDS
    analyser = SegmentAnalyser(
        llm,
        store,
        model=model,
        prompt_version=PROGRESS_PROMPT_VERSION,
        concurrency=settings.PROGRESS_REPORT_CONCURRENCY,
        timeout=timeout,
    )
    return ProgressReportService(
        store,
        vocabulary,
        analyser,
        ReportWriter(llm, model=model, timeout=timeout),
        tasks,
        model=model,
        segment_tokens=settings.PROGRESS_REPORT_SEGMENT_TOKENS,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    app_logger.configure()
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    runtime = VoiceProviderRuntime()
    registry = SessionRegistry()
    async with AsyncExitStack() as resources:
        resources.push_async_callback(engine.dispose)
        dashboard_client = await resources.enter_async_context(
            httpx.AsyncClient(
                timeout=httpx.Timeout(10, connect=3),
                limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
            )
        )
        # ExitStack closes these in reverse order: sessions/tasks, providers,
        # dashboard HTTP client, and finally the database engine.
        resources.push_async_callback(runtime.close)
        resources.push_async_callback(registry.close)
        try:
            await runtime.start()
        except Exception as error:
            raise RuntimeError(f"Voice backend could not start: {error}") from error
        settings_service = SettingsService(
            SettingsRepository(session_factory), runtime, default_voice=settings.KOKORO_VOICE
        )
        try:
            await settings_service.load()
        except Exception as error:
            raise RuntimeError(f"Learner settings could not load: {error}") from error
        app.state.settings_service = settings_service
        app.state.voice_providers = runtime.dependencies(settings_service.snapshot)
        app.state.session_registry = registry
        app.state.session_repository = SessionRepository(session_factory)
        app.state.vocabulary_repository = VocabularyRepository(session_factory)
        app.state.memory_repository = MemoryRepository(session_factory)
        # Report tasks stop before the providers and the database they use (LIFO).
        progress_tasks = TaskSupervisor()
        resources.push_async_callback(progress_tasks.close)
        app.state.progress_service = create_progress_service(
            runtime.create_llm(), app.state.vocabulary_repository, progress_tasks
        )
        try:
            await app.state.progress_service.recover()
        except Exception as error:
            app_logger.error("progress.recover.failed", exception=error)
        app.state.vocabulary_service = VocabularyService(app.state.vocabulary_repository)
        app.state.vocabulary_definer = VocabularyDefiner(runtime.create_llm())
        app.state.speech_service = SpeechService(app.state.voice_providers)
        app.state.usage_reader = OpenRouterUsageClient(dashboard_client)
        yield
