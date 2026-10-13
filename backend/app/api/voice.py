from __future__ import annotations

import asyncio
import contextlib
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.lib import audio, protocol
from app import settings
from app.controllers.session_registry import SESSIONS
from app.controllers.voice_session import VoiceSession
from app.lib.socket_writer import SocketWriter
from app.services.voice_input import VoiceInputService
from app.lib.logger import app_logger
from app.services import tts as tts_service
from app.services.session_persistence import PersistenceError

logger = app_logger

router = APIRouter(prefix="/api/voice", tags=["voice"])


class SegmentResponse(BaseModel):
    start: float
    end: float
    text: str


class TranscriptionResponse(BaseModel):
    text: str
    segments: list[SegmentResponse]


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class CreateSessionRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class SessionSummary(BaseModel):
    id: UUID
    title: str | None
    status: str
    created_at: datetime
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int | None
    message_count: int


def _persistence(request: Request):
    persistence = getattr(request.app.state, "session_persistence", None)
    if persistence is None:
        raise HTTPException(status_code=503, detail="Conversation storage is unavailable.")
    return persistence


@router.post("/sessions", response_model=SessionSummary, status_code=201)
async def create_session(payload: CreateSessionRequest, request: Request) -> SessionSummary:
    try:
        record = await _persistence(request).create_session(payload.title)
    except PersistenceError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return SessionSummary(**record)


@router.get("/sessions", response_model=list[SessionSummary])
async def list_sessions(request: Request) -> list[SessionSummary]:
    try:
        records = await _persistence(request).list_sessions()
    except PersistenceError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return [SessionSummary(**record) for record in records]


@router.post("/transcribe", response_model=TranscriptionResponse)
async def transcribe_upload(request: Request, audio_file: UploadFile = File(..., alias="audio")) -> TranscriptionResponse:
    deps = request.app.state.voice_deps
    recording = await audio_file.read()
    service = VoiceInputService(deps.create_batch_stt)
    result = await service.transcribe(
        recording, content_type=audio_file.content_type,
        session_id="http-transcribe", capture_id="http-upload",
    )
    return TranscriptionResponse(
        text=result.text,
        segments=[
            SegmentResponse(start=segment.start, end=segment.end, text=segment.text)
            for segment in result.segments
        ],
    )


@router.post("/speak")
async def speak(payload: SpeakRequest, request: Request) -> Response:
    """Complete text -> one valid WAV, using the configured TTS provider."""
    deps = request.app.state.voice_deps
    tts = deps.create_streaming_tts()
    try:
        pcm, sample_rate = await tts.synthesize(payload.text)
    except (tts_service.TtsConnectionError, tts_service.TtsConfigError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if not pcm:
        return Response(status_code=502, content=b"the speech provider returned no audio")
    return Response(content=audio.pcm16_to_wav(pcm, sample_rate), media_type="audio/wav")


@router.websocket("/ws")
async def voice_socket(websocket: WebSocket) -> None:
    origin = websocket.headers.get("origin")
    if origin is not None and not _origin_allowed(origin):
        await websocket.close(code=4403)
        return
    await websocket.accept()
    deps = websocket.app.state.voice_deps
    registry = getattr(websocket.app.state, "session_registry", SESSIONS)
    writer = SocketWriter(websocket)
    session = VoiceSession(
        session_id=protocol.new_id(),
        writer=writer,
        deps=deps,
        close_socket=websocket.close,
        registry=registry,
        persistence=getattr(websocket.app.state, "session_persistence", None),
        vocabulary=getattr(websocket.app.state, "vocabulary_store", None),
    )
    writer.on_failure = lambda reason: asyncio.get_running_loop().create_task(session.request_close())
    registry.register(session)
    try:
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
        await session.on_disconnect()
        await writer.close()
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
