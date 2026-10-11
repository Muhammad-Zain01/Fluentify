from __future__ import annotations

import asyncio
import contextlib
import logging
from functools import partial

from fastapi import APIRouter, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app import audio, protocol, settings
from app.controllers.voice_session import SESSIONS, SocketWriter, VoiceSession
from app.services import providers

logger = logging.getLogger("english_tutor.voice")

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


@router.post("/transcribe", response_model=TranscriptionResponse)
async def transcribe_upload(audio_file: UploadFile = File(..., alias="audio")) -> TranscriptionResponse:
    batch = providers.create_batch_stt()
    result = await run_in_threadpool(
        partial(batch.transcribe, await audio_file.read(), content_type=audio_file.content_type)
    )
    return TranscriptionResponse(
        text=result.text,
        segments=[
            SegmentResponse(start=segment.start, end=segment.end, text=segment.text)
            for segment in result.segments
        ],
    )


@router.post("/speak")
async def speak(payload: SpeakRequest) -> Response:
    """Complete text -> one valid WAV, using the configured TTS provider."""
    tts = providers.create_streaming_tts()
    pcm, sample_rate = await tts.synthesize(payload.text)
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
    deps = getattr(websocket.app.state, "voice_deps", None) or providers.VoiceDeps()
    registry = getattr(websocket.app.state, "session_registry", SESSIONS)
    writer = SocketWriter(websocket)
    session = VoiceSession(
        session_id=protocol.new_id(),
        writer=writer,
        deps=deps,
        close_socket=websocket.close,
        registry=registry,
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
