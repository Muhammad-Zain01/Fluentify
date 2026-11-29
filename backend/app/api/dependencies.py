"""Typed transport dependencies for resources constructed during application startup."""

from typing import Any, cast

from fastapi import HTTPException
from starlette.requests import HTTPConnection

from app.contracts.providers import VoiceProviders
from app.repositories.lessons import LessonRepository
from app.repositories.memory import MemoryRepository
from app.repositories.sessions import SessionRepository
from app.repositories.vocabulary import VocabularyRepository
from app.services.ai_settings import AiSettingsService
from app.services.dashboard import DashboardService
from app.services.lessons.catalog import LessonCatalog
from app.services.lessons.service import LessonService
from app.services.memory_embeddings import MemoryEmbeddings
from app.services.progress.pipeline import ProgressReportService
from app.services.session_titles import SessionTitleService
from app.services.settings import SettingsService
from app.services.vocabulary.definer import VocabularyDefiner
from app.services.vocabulary.embeddings import VocabularyEmbeddings
from app.services.vocabulary.service import VocabularyService
from app.services.voice.registry import SessionRegistry
from app.services.voice.speech import SpeechService


def _require(connection: HTTPConnection, name: str, message: str) -> Any:
    value = getattr(connection.app.state, name, None)
    if value is None:
        raise HTTPException(status_code=503, detail=message)
    return value


def get_settings_service(connection: HTTPConnection) -> SettingsService:
    return cast(SettingsService, _require(connection, "settings_service", "Settings are unavailable."))


def get_ai_settings_service(connection: HTTPConnection) -> AiSettingsService:
    return cast(
        AiSettingsService, _require(connection, "ai_settings_service", "AI settings are unavailable.")
    )


def get_session_repository(connection: HTTPConnection) -> SessionRepository:
    return cast(
        SessionRepository, _require(connection, "session_repository", "Conversation storage is unavailable.")
    )


def get_session_title_service(connection: HTTPConnection) -> SessionTitleService:
    return cast(
        SessionTitleService, _require(connection, "session_title_service", "Session titles are unavailable.")
    )


def get_vocabulary_repository(connection: HTTPConnection) -> VocabularyRepository:
    return cast(
        VocabularyRepository,
        _require(connection, "vocabulary_repository", "Vocabulary storage is unavailable."),
    )


def get_memory_repository(connection: HTTPConnection) -> MemoryRepository:
    return cast(
        MemoryRepository, _require(connection, "memory_repository", "Learning memory is unavailable.")
    )


def get_vocabulary_service(connection: HTTPConnection) -> VocabularyService:
    return cast(
        VocabularyService, _require(connection, "vocabulary_service", "Vocabulary storage is unavailable.")
    )


def get_vocabulary_embeddings(connection: HTTPConnection) -> VocabularyEmbeddings:
    return cast(
        VocabularyEmbeddings,
        _require(connection, "vocabulary_embeddings", "Vocabulary suggestions are unavailable."),
    )


def get_vocabulary_definer(connection: HTTPConnection) -> VocabularyDefiner:
    return cast(
        VocabularyDefiner,
        _require(connection, "vocabulary_definer", "Vocabulary definitions are unavailable."),
    )


def get_progress_service(connection: HTTPConnection) -> ProgressReportService:
    return cast(
        ProgressReportService, _require(connection, "progress_service", "Progress reports are unavailable.")
    )


def get_dashboard_service(connection: HTTPConnection) -> DashboardService:
    return cast(DashboardService, _require(connection, "dashboard_service", "The dashboard is unavailable."))


def get_voice_providers(connection: HTTPConnection) -> VoiceProviders:
    return cast(VoiceProviders, _require(connection, "voice_providers", "Voice providers are unavailable."))


def get_session_registry(connection: HTTPConnection) -> SessionRegistry:
    return cast(SessionRegistry, _require(connection, "session_registry", "Voice sessions are unavailable."))


def get_speech_service(connection: HTTPConnection) -> SpeechService:
    return cast(SpeechService, _require(connection, "speech_service", "Speech is unavailable."))


def get_lesson_service(connection: HTTPConnection) -> LessonService:
    return cast(LessonService, _require(connection, "lesson_service", "Lessons are unavailable."))


def get_lesson_catalog(connection: HTTPConnection) -> LessonCatalog:
    return cast(LessonCatalog, _require(connection, "lesson_catalog", "Lessons are unavailable."))


def get_lesson_repository(connection: HTTPConnection) -> LessonRepository:
    return cast(LessonRepository, _require(connection, "lesson_repository", "Lessons are unavailable."))


def get_memory_embeddings(connection: HTTPConnection) -> MemoryEmbeddings:
    return cast(MemoryEmbeddings, _require(connection, "memory_embeddings", "Memory recall is unavailable."))
