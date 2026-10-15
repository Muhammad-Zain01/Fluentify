"""Batch transcription service; native model inference never blocks WS receive."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

from app.contracts import stt
from app.lib.logger import AppLogger, app_logger


class VoiceInputService:
    def __init__(
        self, create_transcriber: Callable[[], stt.BatchStt], *, logger: AppLogger = app_logger
    ) -> None:
        self._create_transcriber = create_transcriber
        self._logger = logger

    async def transcribe(
        self, recording: bytes, *, content_type: str | None, session_id: str, capture_id: str
    ) -> stt.Transcription:
        started = time.monotonic()
        transcriber = self._create_transcriber()
        result = await asyncio.to_thread(transcriber.transcribe, recording, content_type=content_type)
        self._logger.event(
            "stt.batch.completed",
            session_id=session_id,
            capture_id=capture_id,
            stt_ms=round((time.monotonic() - started) * 1000, 2),
            chars=len(result.text.strip()),
        )
        return result
