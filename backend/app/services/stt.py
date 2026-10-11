from __future__ import annotations

import threading
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from faster_whisper import WhisperModel

from app import settings


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Transcription:
    text: str
    segments: list[Segment]


class SttService:
    def __init__(self) -> None:
        if Path(settings.WHISPER_MODEL).is_dir():
            model_path = settings.WHISPER_MODEL
        elif (settings.WHISPER_DIR / "model.bin").is_file():
            model_path = str(settings.WHISPER_DIR)
        else:
            raise RuntimeError(
                "Whisper model files are missing. Run "
                "`python scripts/download_models.py` from the backend directory."
            )
        self._model = WhisperModel(
            model_path,
            device=settings.WHISPER_DEVICE,
            compute_type=settings.WHISPER_COMPUTE_TYPE,
        )

    def transcribe(self, audio: bytes) -> Transcription:
        segments, _info = self._model.transcribe(
            BytesIO(audio),
            language=settings.WHISPER_LANGUAGE,
            beam_size=1,
            vad_filter=True,
            initial_prompt=settings.WHISPER_INITIAL_PROMPT,
        )
        items = [
            Segment(start=segment.start, end=segment.end, text=segment.text.strip())
            for segment in segments
        ]
        text = " ".join(item.text for item in items).strip()
        return Transcription(text=text, segments=items)


_service: SttService | None = None
_lock = threading.Lock()


def get_stt_service() -> SttService:
    global _service
    if _service is None:
        with _lock:
            if _service is None:
                _service = SttService()
    return _service
