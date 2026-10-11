from __future__ import annotations

import re
import threading
import wave
from collections.abc import Iterator
from io import BytesIO

import numpy as np
from kokoro_onnx import Kokoro

from app import settings

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_MAX_CHUNK_CHARS = 400


class TtsService:
    def __init__(self) -> None:
        model_path = settings.KOKORO_DIR / "kokoro-v1.0.onnx"
        voices_path = settings.KOKORO_DIR / "voices-v1.0.bin"
        if not model_path.is_file() or not voices_path.is_file():
            raise RuntimeError(
                "Kokoro model files are missing. Run "
                "`python scripts/download_models.py` from the backend directory."
            )
        self._kokoro = Kokoro(str(model_path), str(voices_path))

    def stream(self, text: str) -> Iterator[bytes]:
        for chunk in _split_chunks(text):
            samples, sample_rate = self._kokoro.create(
                chunk,
                voice=settings.KOKORO_VOICE,
                speed=settings.KOKORO_SPEED,
                lang=settings.KOKORO_LANG,
            )
            yield _to_wav(samples, sample_rate)


_service: TtsService | None = None
_lock = threading.Lock()


def get_tts_service() -> TtsService:
    global _service
    if _service is None:
        with _lock:
            if _service is None:
                _service = TtsService()
    return _service


def _split_chunks(text: str) -> list[str]:
    sentences = [sentence.strip() for sentence in _SENTENCE_RE.split(text.strip()) if sentence.strip()]
    chunks: list[str] = []
    current = ""

    for sentence in sentences:
        while len(sentence) > _MAX_CHUNK_CHARS:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(sentence[:_MAX_CHUNK_CHARS])
            sentence = sentence[_MAX_CHUNK_CHARS:].strip()

        if not sentence:
            continue
        if not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= _MAX_CHUNK_CHARS:
            current = f"{current} {sentence}"
        else:
            chunks.append(current)
            current = sentence

    if current:
        chunks.append(current)
    return chunks


def _to_wav(samples: np.ndarray, sample_rate: int) -> bytes:
    pcm = np.clip(samples, -1.0, 1.0)
    pcm = (pcm * 32767.0).astype(np.int16)
    buffer = BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm.tobytes())
    return buffer.getvalue()
