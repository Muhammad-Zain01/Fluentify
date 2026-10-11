from __future__ import annotations

from collections.abc import Iterator

from app import settings
from app.services import llm
from app.services.stt import Transcription, get_stt_service
from app.services.tts import get_tts_service


def transcribe_audio(audio: bytes) -> Transcription:
    return get_stt_service().transcribe(audio)


def stream_speech(text: str) -> Iterator[bytes]:
    return get_tts_service().stream(text)


class VoiceConversation:
    def __init__(self) -> None:
        self._history: list[dict[str, str]] = []

    def transcribe(self, audio: bytes) -> Transcription:
        result = transcribe_audio(audio)
        if result.text:
            self.add_message(result.text)
        return result

    def add_message(self, text: str) -> None:
        self._history.append({"role": "user", "content": text})

    def respond(self) -> str:
        reply = llm.complete(self._history)
        if reply:
            self._history.append({"role": "assistant", "content": reply})
            if len(self._history) > settings.LLM_MAX_HISTORY:
                del self._history[: len(self._history) - settings.LLM_MAX_HISTORY]
        return reply
