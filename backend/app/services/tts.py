from __future__ import annotations

import re
import threading
import wave
from io import BytesIO
from pathlib import Path

import numpy as np
from kokoro_onnx import Kokoro

from app import settings

_lock = threading.Lock()
_kokoro: Kokoro | None = None

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_MAX_CHUNK_CHARS = 400


def _get_kokoro() -> Kokoro:
    global _kokoro
    if _kokoro is None:
        with _lock:
            if _kokoro is None:
                model_path = Path(settings.KOKORO_MODEL_PATH)
                voices_path = Path(settings.KOKORO_VOICES_PATH)
                if not model_path.is_file() or not voices_path.is_file():
                    raise RuntimeError(
                        "Kokoro model files are missing. Run "
                        "`python scripts/download_models.py` from the backend directory."
                    )
                _kokoro = Kokoro(str(model_path), str(voices_path))
    return _kokoro


def synthesize(text: str) -> bytes:
    kokoro = _get_kokoro()
    chunks = _split_chunks(text)
    if not chunks:
        return b""

    parts: list[np.ndarray] = []
    sample_rate = 24000
    for chunk in chunks:
        samples, sample_rate = kokoro.create(
            chunk,
            voice=settings.KOKORO_VOICE,
            speed=settings.KOKORO_SPEED,
            lang=settings.KOKORO_LANG,
        )
        parts.append(samples)

    return _to_wav(np.concatenate(parts), sample_rate)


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
