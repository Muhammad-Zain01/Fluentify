from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app.controllers.voice_controller import VoiceConversation

router = APIRouter(prefix="/api/voice", tags=["voice"])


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
    except WebSocketDisconnect:
        pass


async def _handle_turn(websocket: WebSocket, conversation: VoiceConversation, audio: bytes) -> None:
    await websocket.send_json({"type": "status", "state": "transcribing"})
    try:
        transcript = await run_in_threadpool(conversation.transcribe, audio)
    except Exception as error:
        await websocket.send_json({"type": "error", "message": str(error)})
        return

    if not transcript:
        await websocket.send_json(
            {"type": "empty", "message": "I didn't catch that — hold the button and speak a little louder."}
        )
        return

    await websocket.send_json({"type": "transcript", "text": transcript})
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

    try:
        audio_out = await run_in_threadpool(conversation.speak, reply)
    except Exception as error:
        await websocket.send_json({"type": "error", "message": str(error)})
        return

    await websocket.send_json({"type": "audio", "format": "wav"})
    await websocket.send_bytes(audio_out)
