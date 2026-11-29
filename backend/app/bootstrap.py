"""Composition root for voice-provider adapters and application lifetimes."""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from collections.abc import Callable
from contextlib import AsyncExitStack, asynccontextmanager

import httpx
from fastapi import FastAPI

from app import settings
from app.contracts import llm as llm_service
from app.contracts import stt as stt_service
from app.contracts import tts as tts_service
from app.contracts.ai_settings import LocalSetup
from app.contracts.providers import ProviderConfigError, VoiceProviders
from app.domain.ai_settings import AiPreferences, tts_sample_rate
from app.domain.settings import LearnerPreferences
from app.lib.database import engine, session_factory
from app.lib.llm.openrouter_usage import OpenRouterUsageClient
from app.lib.llm.router import LlmRouter
from app.lib.logger import app_logger
from app.lib.provider_directory import HttpProviderDirectory
from app.lib.secret_store import FileSecretStore
from app.lib.seed_files import load_lesson_seed
from app.lib.stt import providers as stt_adapters
from app.lib.stt.cloud import CloudStt
from app.lib.tasks import TaskSupervisor
from app.lib.tts.cloud import CloudSpeechTts
from app.lib.tts.kokoro_fastapi import KokoroFastApiTts, fetch_voice_ids
from app.repositories.ai_settings import AiSettingsRepository
from app.repositories.dashboard import DashboardRepository
from app.repositories.lessons import LessonRepository
from app.repositories.memory import MemoryRepository
from app.repositories.progress import ProgressRepository
from app.repositories.sessions import SessionRepository
from app.repositories.settings import SettingsRepository
from app.repositories.vocabulary import VocabularyRepository
from app.services.ai_settings import AiSettingsService
from app.services.dashboard import DashboardService
from app.services.lessons.catalog import LessonCatalog
from app.services.lessons.generator import LessonGenerator
from app.services.lessons.service import LessonService
from app.services.memory_embeddings import MemoryEmbeddings
from app.services.progress.analyser import SEGMENT_PROMPT_VERSION, SegmentAnalyser
from app.services.progress.pipeline import ProgressReportService
from app.services.progress.writer import ReportWriter
from app.services.session_titles import SessionTitleService, SessionTitleWriter
from app.services.settings import SettingsService
from app.services.vocabulary.definer import VocabularyDefiner
from app.services.vocabulary.embeddings import VocabularyEmbeddings
from app.services.vocabulary.service import VocabularyService
from app.services.voice.registry import SessionRegistry
from app.services.voice.speech import SpeechService

LOCAL_CHECK_SECONDS = 3


def batch_stt_available() -> bool:
    return stt_adapters.parakeet_mlx_available()


class _LazyParakeet:
    """Loads the local model on first use, inside the transcription worker thread."""

    def __init__(self, load: Callable[[], stt_service.BatchStt]) -> None:
        self._load = load

    def transcribe(self, audio: bytes, *, content_type: str | None = None) -> stt_service.Transcription:
        return self._load().transcribe(audio, content_type=content_type)


class VoiceProviderRuntime:
    """Application-owned shared clients; sessions receive bound provider factories."""

    def __init__(self) -> None:
        # Local speech until `use_ai_settings` connects the choices made in Settings.
        self._ai: Callable[[], AiPreferences] = AiPreferences
        self._key: Callable[[str], str | None] = lambda provider: None
        self._llm = LlmRouter(lambda: self._ai(), lambda provider: self._key(provider))
        self._parakeet: stt_service.BatchStt | None = None
        self._parakeet_lock = threading.Lock()
        self._tts_http: httpx.AsyncClient | None = None
        self._started = False

    def use_ai_settings(
        self, preferences: Callable[[], AiPreferences], key: Callable[[str], str | None]
    ) -> None:
        self._ai, self._key = preferences, key

    def dependencies(
        self, settings_snapshot: Callable[[], LearnerPreferences] | None = None
    ) -> VoiceProviders:
        return VoiceProviders(
            create_batch_stt=self.create_batch_stt,
            batch_stt_available=self.batch_stt_available,
            create_llm=lambda: self._llm,
            create_streaming_tts=self.create_streaming_tts,
            settings_snapshot=settings_snapshot,
            create_tts_for_voice=self.create_tts_for_voice,
            speech_identity=self.speech_identity,
        )

    def batch_stt_available(self) -> bool:
        provider = self._ai().stt_provider
        return batch_stt_available() if provider == "local" else bool(self._key(provider))

    async def local_setup(self) -> LocalSetup:
        package, model = stt_adapters.parakeet_setup()
        try:
            # Also true for a Kokoro started another way, such as with Docker.
            async with asyncio.timeout(LOCAL_CHECK_SECONDS):
                running = settings.KOKORO_VOICE in await self.available_voice_ids()
        except (tts_service.TtsConnectionError, TimeoutError):
            running = False
        return LocalSetup(
            apple_silicon=stt_adapters.apple_silicon(),
            parakeet_package=package,
            parakeet_model=model,
            kokoro_installed=settings.KOKORO_PYTHON.exists(),
            kokoro_running=running,
        )

    def search_by_meaning_available(self) -> bool:
        return self._llm.embedding_provider() is not None

    def create_batch_stt(self) -> stt_service.BatchStt:
        preferences = self._ai()
        if preferences.stt_provider != "local":
            return CloudStt(
                provider=preferences.stt_provider,
                api_key=self._key(preferences.stt_provider),
                model=preferences.stt_model,
            )
        if self._parakeet is not None:
            return self._parakeet
        if not self._started:
            raise ProviderConfigError("The local transcriber has not started.")
        return _LazyParakeet(self._load_parakeet)

    def _load_parakeet(self) -> stt_service.BatchStt:
        with self._parakeet_lock:
            if self._parakeet is None:
                self._parakeet = stt_adapters.ParakeetMlxStt()
            return self._parakeet

    def create_llm(self) -> llm_service.LlmClient:
        return self._llm

    def create_embedder(self) -> llm_service.TextEmbedder:
        return self._llm

    def create_streaming_tts(self) -> tts_service.StreamingTts:
        return self.create_tts_for_voice(settings.KOKORO_VOICE)

    def create_tts_for_voice(self, voice: str) -> tts_service.StreamingTts:
        """`voice` is the local voice; cloud providers speak with the voice saved for them."""
        preferences = self._ai()
        if preferences.tts_provider != "local":
            return self.create_cloud_tts(preferences)
        return self.create_local_tts(voice)

    def create_local_tts(self, voice: str) -> tts_service.StreamingTts:
        return KokoroFastApiTts(
            base_url=settings.KOKORO_BASE_URL,
            model=settings.KOKORO_MODEL,
            voice=voice,
            speed=settings.KOKORO_SPEED,
            client=self._speech_client(),
        )

    def create_cloud_tts(self, preferences: AiPreferences) -> tts_service.StreamingTts:
        provider, model = preferences.tts_provider, preferences.tts_model
        return CloudSpeechTts(
            provider=provider,
            api_key=self._key(provider),
            model=model,
            voice=preferences.tts_voice,
            sample_rate=tts_sample_rate(provider, model),
            client=self._speech_client(),
        )

    def speech_identity(self) -> str:
        preferences = self._ai()
        return f"{preferences.tts_provider}:{preferences.tts_model}:{preferences.tts_voice}"

    def _speech_client(self) -> httpx.AsyncClient:
        if self._tts_http is None:
            raise tts_service.TtsConnectionError("The speech service has not started.")
        return self._tts_http

    async def available_voice_ids(self) -> list[str]:
        return await fetch_voice_ids(self._speech_client(), settings.KOKORO_BASE_URL)

    async def start(self) -> None:
        """Warm up the local models in use. A missing one never stops the app:
        its error is reported when it is needed, and Settings can choose another provider."""
        settings.validate_voice_config()
        try:
            self._tts_http = httpx.AsyncClient(
                timeout=httpx.Timeout(90, connect=3),
                limits=httpx.Limits(max_connections=16, max_keepalive_connections=8),
            )
            self._started = True
            preferences = self._ai()
            if preferences.stt_provider == "local":
                try:
                    await asyncio.to_thread(self._load_parakeet)
                except stt_service.SttConfigError as error:
                    app_logger.event("stt.local.unavailable", level=logging.WARNING, reason=str(error))
            if preferences.tts_provider == "local":
                adapter = self.create_local_tts(settings.KOKORO_VOICE)
                try:
                    async with asyncio.timeout(settings.VOICE_TTS_READY_TIMEOUT_SECONDS):
                        await adapter.connect()
                except (tts_service.TtsConnectionError, tts_service.TtsConfigError, TimeoutError) as error:
                    app_logger.event("tts.local.unavailable", level=logging.WARNING, reason=str(error))
                finally:
                    await adapter.close()
        except BaseException:
            await self.close()
            raise

    async def close(self) -> None:
        self._parakeet = None
        self._started = False
        try:
            await self._llm.aclose()
        finally:
            client, self._tts_http = self._tts_http, None
            if client is not None:
                await client.aclose()


def create_progress_service(
    llm: llm_service.LlmClient,
    vocabulary: VocabularyRepository,
    tasks: TaskSupervisor,
    model: Callable[[], str],
) -> ProgressReportService:
    store = ProgressRepository(session_factory)
    timeout = settings.PROGRESS_REPORT_TIMEOUT_SECONDS
    analyser = SegmentAnalyser(
        llm,
        store,
        model=model,
        prompt_version=SEGMENT_PROMPT_VERSION,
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


async def backfill_embeddings(embeddings: VocabularyEmbeddings, memory: MemoryEmbeddings) -> None:
    """Vectors for vocabulary and personal memories saved while embeddings were unavailable."""
    try:
        await embeddings.backfill()
    except Exception as error:
        app_logger.event(
            "vocabulary.embeddings.backfill_failed", level=logging.WARNING, error=type(error).__name__
        )
    await memory.backfill_quietly()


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
        provider_client = await resources.enter_async_context(
            httpx.AsyncClient(timeout=httpx.Timeout(20, connect=5))
        )
        ai_settings = AiSettingsService(
            AiSettingsRepository(session_factory),
            FileSecretStore(settings.SECRETS_FILE),
            HttpProviderDirectory(provider_client),
            runtime,
        )
        try:
            await ai_settings.load()
        except Exception as error:
            raise RuntimeError(f"AI settings could not load: {error}") from error
        runtime.use_ai_settings(ai_settings.snapshot, ai_settings.key)
        app.state.ai_settings_service = ai_settings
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
        app.state.session_title_service = SessionTitleService(
            app.state.session_repository, SessionTitleWriter(runtime.create_llm())
        )
        app.state.vocabulary_repository = VocabularyRepository(session_factory)
        app.state.memory_repository = MemoryRepository(session_factory)
        # Report tasks stop before the providers and the database they use (LIFO).
        progress_tasks = TaskSupervisor()
        resources.push_async_callback(progress_tasks.close)
        app.state.progress_service = create_progress_service(
            runtime.create_llm(),
            app.state.vocabulary_repository,
            progress_tasks,
            lambda: ai_settings.snapshot().helper_model,
        )
        try:
            await app.state.progress_service.recover()
        except Exception as error:
            app_logger.error("progress.recover.failed", exception=error)
        app.state.vocabulary_embeddings = VocabularyEmbeddings(
            runtime.create_embedder(), app.state.vocabulary_repository
        )
        app.state.vocabulary_service = VocabularyService(
            app.state.vocabulary_repository, app.state.vocabulary_embeddings
        )
        # Vectors for items added by seeding or saved while embeddings were unavailable;
        # like report tasks, it stops before the providers and the database (LIFO).
        embedding_tasks = TaskSupervisor()
        resources.push_async_callback(embedding_tasks.close)
        app.state.memory_embeddings = MemoryEmbeddings(runtime.create_embedder(), app.state.memory_repository)
        embedding_tasks.start(
            backfill_embeddings(app.state.vocabulary_embeddings, app.state.memory_embeddings)
        )
        # A newly saved key may make embeddings available without a restart.
        ai_settings.on_key_saved = lambda: embedding_tasks.start(
            backfill_embeddings(app.state.vocabulary_embeddings, app.state.memory_embeddings)
        )
        try:
            library = load_lesson_seed()
        except Exception as error:
            raise RuntimeError(f"The lesson library could not load: {error}") from error
        app.state.lesson_repository = LessonRepository(session_factory)
        app.state.lesson_catalog = LessonCatalog(library, app.state.lesson_repository)
        app.state.lesson_service = LessonService(
            app.state.lesson_catalog,
            app.state.lesson_repository,
            app.state.memory_repository,
            LessonGenerator(runtime.create_llm()),
        )
        app.state.vocabulary_definer = VocabularyDefiner(runtime.create_llm())
        app.state.speech_service = SpeechService(app.state.voice_providers)
        app.state.dashboard_service = DashboardService(
            DashboardRepository(session_factory),
            settings=settings_service,
            progress=app.state.progress_service,
            lessons=app.state.lesson_service,
            lesson_repository=app.state.lesson_repository,
            catalog=app.state.lesson_catalog,
            credits=OpenRouterUsageClient(dashboard_client, api_key=lambda: ai_settings.key("openrouter")),
        )
        yield
