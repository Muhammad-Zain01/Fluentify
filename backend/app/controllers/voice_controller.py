from __future__ import annotations

from app import settings
from app.services import llm, stt, tts


class VoiceConversation:
    def __init__(self) -> None:
        self._history: list[dict[str, str]] = []

    def transcribe(self, audio: bytes) -> str:
        transcript = stt.transcribe(audio)
        if transcript:
            self._history.append({"role": "user", "content": transcript})
        return transcript

    def respond(self) -> str:
        reply = llm.complete(self._history)
        if reply:
            self._history.append({"role": "assistant", "content": reply})
            if len(self._history) > settings.LLM_MAX_HISTORY:
                del self._history[: len(self._history) - settings.LLM_MAX_HISTORY]
        return reply

    def speak(self, text: str) -> bytes:
        return tts.synthesize(text)
