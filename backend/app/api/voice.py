from __future__ import annotations

import contextlib
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import Response

from app import settings
from app.api.dependencies import (
    get_lesson_catalog,
    get_lesson_repository,
    get_memory_embeddings,
    get_memory_repository,
    get_session_registry,
    get_session_repository,
    get_session_title_service,
    get_speech_service,
    get_vocabulary_embeddings,
    get_vocabulary_repository,
    get_voice_providers,
)
from app.contracts.persistence import PersistenceError, SessionNotFound
from app.contracts.providers import VoiceProviders
from app.contracts.speech import InvalidRecording, InvalidSpeechOutput, SpeechError, SpeechTimeout
from app.controllers.voice_session import VoiceSession
from app.lib import protocol
from app.lib.logger import app_logger
from app.lib.socket_writer import SocketWriter
from app.repositories.lessons import LessonRepository
from app.repositories.memory import MemoryRepository
from app.repositories.sessions import SessionRepository
from app.repositories.vocabulary import VocabularyRepository
from app.schemas.voice import (
    CreateSessionRequest,
    RenameSessionRequest,
    SegmentResponse,
    SessionSummary,
    SpeakRequest,
    TranscriptionResponse,
)
from app.services.lessons.catalog import LessonCatalog
from app.services.memory_embeddings import MemoryEmbeddings
from app.services.session_titles import NothingToTitle, SessionTitleService, TitleError
from app.services.vocabulary.embeddings import VocabularyEmbeddings
from app.services.voice.registry import SessionRegistry
from app.services.voice.speech import SpeechService

logger = app_logger

router = APIRouter(prefix="/api/voice", tags=["voice"])


SessionDep = Annotated[SessionRepository, Depends(get_session_repository)]
SpeechDep = Annotated[SpeechService, Depends(get_speech_service)]
ProvidersDep = Annotated[VoiceProviders, Depends(get_voice_providers)]
RegistryDep = Annotated[SessionRegistry, Depends(get_session_registry)]
VocabularyDep = Annotated[VocabularyRepository, Depends(get_vocabulary_repository)]
MemoryDep = Annotated[MemoryRepository, Depends(get_memory_repository)]
EmbeddingsDep = Annotated[VocabularyEmbeddings, Depends(get_vocabulary_embeddings)]
MemoryEmbeddingsDep = Annotated[MemoryEmbeddings, Depends(get_memory_embeddings)]
LessonCatalogDep = Annotated[LessonCatalog, Depends(get_lesson_catalog)]
LessonRepositoryDep = Annotated[LessonRepository, Depends(get_lesson_repository)]
TitlesDep = Annotated[SessionTitleService, Depends(get_session_title_service)]


def _speech_error(error: SpeechError) -> HTTPException:
    if isinstance(error, SpeechTimeout):
        status = 504
    elif isinstance(error, InvalidRecording):
        status = 422
    elif isinstance(error, InvalidSpeechOutput):
        status = 502
    else:
        status = 503
    return HTTPException(status_code=status, detail=str(error))


@router.post("/sessions", response_model=SessionSummary, status_code=201)
async def create_session(payload: CreateSessionRequest, repository: SessionDep) -> SessionSummary:
    try:
        record = await repository.create_session(payload.title)
    except PersistenceError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return SessionSummary(**record)


@router.get("/sessions", response_model=list[SessionSummary])
async def list_sessions(repository: SessionDep) -> list[SessionSummary]:
    try:
        records = await repository.list_sessions()
    except PersistenceError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return [SessionSummary(**record) for record in records]


def _session_error(error: PersistenceError) -> HTTPException:
    return HTTPException(status_code=404 if isinstance(error, SessionNotFound) else 503, detail=str(error))


@router.get("/sessions/{session_id}", response_model=SessionSummary)
async def get_session(session_id: UUID, repository: SessionDep) -> SessionSummary:
    try:
        return SessionSummary(**await repository.get_session(session_id))
    except PersistenceError as error:
        raise _session_error(error) from error


@router.patch("/sessions/{session_id}", response_model=SessionSummary)
async def rename_session(
    session_id: UUID, payload: RenameSessionRequest, repository: SessionDep
) -> SessionSummary:
    try:
        return SessionSummary(**await repository.rename(session_id, payload.title))
    except PersistenceError as error:
        raise _session_error(error) from error


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(session_id: UUID, repository: SessionDep, registry: RegistryDep) -> Response:
    # An open socket would recreate the row with its next message.
    if registry.live_for_database(str(session_id)) is not None:
        raise HTTPException(status_code=409, detail="Close this conversation before deleting it.")
    try:
        await repository.delete_session(session_id)
    except PersistenceError as error:
        raise _session_error(error) from error
    return Response(status_code=204)


@router.post("/sessions/{session_id}/title", response_model=SessionSummary)
async def regenerate_session_title(session_id: UUID, titles: TitlesDep) -> SessionSummary:
    try:
        return SessionSummary(**await titles.regenerate(session_id))
    except TitleError as error:
        status = 422 if isinstance(error, NothingToTitle) else 502
        raise HTTPException(status_code=status, detail=str(error)) from error
    except PersistenceError as error:
        raise _session_error(error) from error


@router.post("/transcribe", response_model=TranscriptionResponse)
async def transcribe_upload(
    service: SpeechDep, audio_file: UploadFile = File(..., alias="audio")
) -> TranscriptionResponse:
    recording = await audio_file.read(settings.VOICE_MAX_RECORDING_BYTES + 1)
    if len(recording) > settings.VOICE_MAX_RECORDING_BYTES:
        raise HTTPException(status_code=413, detail="That recording was too large. Try a shorter recording.")
    try:
        result = await service.transcribe(recording, content_type=audio_file.content_type)
    except SpeechError as error:
        raise _speech_error(error) from error
    return TranscriptionResponse(
        text=result.text,
        segments=[
            SegmentResponse(start=segment.start, end=segment.end, text=segment.text)
            for segment in result.segments
        ],
    )


@router.post("/speak")
async def speak(payload: SpeakRequest, service: SpeechDep) -> Response:
    try:
        wav = await service.speak(payload.text)
    except SpeechError as error:
        raise _speech_error(error) from error
    return Response(content=wav, media_type="audio/wav")


@router.websocket("/ws")
async def voice_socket(
    websocket: WebSocket,
    deps: ProvidersDep,
    registry: RegistryDep,
    persistence: SessionDep,
    vocabulary: VocabularyDep,
    memory: MemoryDep,
    embeddings: EmbeddingsDep,
    memory_embeddings: MemoryEmbeddingsDep,
    lessons: LessonCatalogDep,
    lesson_repository: LessonRepositoryDep,
) -> None:
    origin = websocket.headers.get("origin")
    if origin is not None and not _origin_allowed(origin):
        await websocket.close(code=4403)
        return
    await websocket.accept()
    writer = SocketWriter(websocket)
    session = VoiceSession(
        session_id=protocol.new_id(),
        writer=writer,
        deps=deps,
        close_socket=websocket.close,
        registry=registry,
        persistence=persistence,
        vocabulary=vocabulary,
        memory=memory,
        vocabulary_embeddings=embeddings,
        memory_embeddings=memory_embeddings,
        lessons=lessons,
        lesson_repository=lesson_repository,
    )
    writer.on_failure = lambda reason: session.request_close()
    try:
        registry.register(session)
        while not session.closed:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            if message.get("bytes") is not None:
                await session.handle_binary(message["bytes"])
            elif message.get("text") is not None:
                await session.handle_text(message["text"])
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.warning("voice socket failed", exc_info=True)
    finally:
        try:
            await session.on_disconnect()
        finally:
            try:
                await writer.close()
            finally:
                registry.drop_session(session)
                with contextlib.suppress(Exception):
                    await websocket.close()


def _origin_allowed(origin: str) -> bool:
    if "*" in settings.FRONTEND_ORIGINS:
        return True
    if origin in settings.FRONTEND_ORIGINS:
        return True
    # Vite can be opened through either loopback hostname. Keep the port and
    # scheme identical and do not extend this exception to remote origins.
    from urllib.parse import urlsplit

    requested = urlsplit(origin)
    for allowed in settings.FRONTEND_ORIGINS:
        configured = urlsplit(allowed)
        if (
            requested.hostname in ("localhost", "127.0.0.1", "::1")
            and configured.hostname in ("localhost", "127.0.0.1", "::1")
            and requested.scheme == configured.scheme
            and requested.port == configured.port
            and not requested.path
            and not requested.query
            and not requested.fragment
            and not requested.username
        ):
            return True
    return False
