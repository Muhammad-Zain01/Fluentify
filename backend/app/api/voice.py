from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.controllers.voice_controller import (
    VoiceConversation,
    stream_speech,
    transcribe_audio,
)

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
async def transcribe_upload(audio: UploadFile = File(...)) -> TranscriptionResponse:
    result = await run_in_threadpool(transcribe_audio, await audio.read())
    return TranscriptionResponse(
        text=result.text,
        segments=[
            SegmentResponse(start=segment.start, end=segment.end, text=segment.text)
            for segment in result.segments
        ],
    )


@router.post("/speak")
async def speak(payload: SpeakRequest) -> StreamingResponse:
    return StreamingResponse(_stream_audio(payload.text), media_type="audio/wav")


@router.websocket("/ws")
async def voice_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    conversation = VoiceConversation()
    await websocket.send_json({"type": "ready"})

    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            if message.get("bytes") is not None:
                try:
                    await _handle_turn(websocket, conversation, message["bytes"])
                except (WebSocketDisconnect, RuntimeError):
                    break
            elif message.get("text") is not None:
                try:
                    payload = json.loads(message["text"])
                    text = payload.get("text") if isinstance(payload, dict) else None
                    if (
                        not isinstance(payload, dict)
                        or payload.get("type") != "text"
                        or not isinstance(text, str)
                        or not 1 <= len(text.strip()) <= 2000
                    ):
                        await websocket.send_json(
                            {"type": "error", "message": "Send a text message between 1 and 2000 characters."}
                        )
                        continue
                    conversation.add_message(text.strip())
                    await _handle_reply(websocket, conversation)
                except json.JSONDecodeError:
                    await websocket.send_json({"type": "error", "message": "Invalid message format."})
                except (WebSocketDisconnect, RuntimeError):
                    break
    except WebSocketDisconnect:
        pass


async def _stream_audio(text: str) -> AsyncIterator[bytes]:
    iterator = stream_speech(text)
    while True:
        chunk = await run_in_threadpool(next, iterator, None)
        if chunk is None:
            break
        yield chunk


async def _handle_turn(websocket: WebSocket, conversation: VoiceConversation, audio: bytes) -> None:
    await websocket.send_json({"type": "status", "state": "transcribing"})
    try:
        transcript = await run_in_threadpool(conversation.transcribe, audio)
    except Exception as error:
        await websocket.send_json({"type": "error", "message": str(error)})
        return

    if not transcript.text:
        await websocket.send_json(
            {"type": "empty", "message": "I didn't catch that — try recording again and speak a little louder."}
        )
        return

    await websocket.send_json({"type": "transcript", "text": transcript.text})
    await _handle_reply(websocket, conversation)


async def _handle_reply(websocket: WebSocket, conversation: VoiceConversation) -> None:
    await websocket.send_json({"type": "status", "state": "thinking"})

    try:
        reply = await run_in_threadpool(conversation.respond)
    except Exception as error:
        await websocket.send_json({"type": "error", "message": str(error)})
        return

    if not reply:
        await websocket.send_json({"type": "empty", "message": "No reply came back — please try again."})
        return

    await websocket.send_json({"type": "reply", "text": reply})
    await websocket.send_json({"type": "status", "state": "speaking"})

    index = 0
    try:
        async for chunk in _stream_audio(reply):
            await websocket.send_json({"type": "audio", "format": "wav", "index": index})
            await websocket.send_bytes(chunk)
            index += 1
    except Exception as error:
        await websocket.send_json({"type": "error", "message": str(error)})
        return

    await websocket.send_json({"type": "audio_end"})
