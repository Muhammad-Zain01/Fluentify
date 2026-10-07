from __future__ import annotations

import threading
from io import BytesIO

from faster_whisper import WhisperModel

from app import settings

_model: WhisperModel | None = None
_lock = threading.Lock()


def _get_model() -> WhisperModel:
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                _model = WhisperModel(
                    settings.WHISPER_MODEL,
                    device=settings.WHISPER_DEVICE,
                    compute_type=settings.WHISPER_COMPUTE_TYPE,
                )
    return _model


def transcribe(audio: bytes) -> str:
    model = _get_model()
    segments, _info = model.transcribe(
        BytesIO(audio),
        language=settings.WHISPER_LANGUAGE,
        beam_size=1,
        vad_filter=True,
    )
    return " ".join(segment.text.strip() for segment in segments).strip()
