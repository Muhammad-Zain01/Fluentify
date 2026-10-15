"""Own recorded-utterance capture and transcription tasks."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from uuid import uuid4

from app import settings
from app.contracts.providers import VoiceProviders
from app.contracts.voice import TranscriptFinal, VoiceEventSink, VoiceStatus
from app.lib.logger import app_logger
from app.services.voice.input import VoiceInputService
from app.services.voice.input_state import CaptureState


class CaptureService:
    def __init__(
        self,
        *,
        session_id: str,
        providers: VoiceProviders,
        sink: VoiceEventSink,
        commit_user: Callable[[str], Awaitable[bool]],
        start_reply: Callable[[str | None], Awaitable[None]],
        is_closed: Callable[[], bool],
    ) -> None:
        self.session_id = session_id
        self._sink = sink
        self._commit_user, self._start_reply, self._is_closed = commit_user, start_reply, is_closed
        self._voice_input = VoiceInputService(providers.create_batch_stt)
        self._capture: CaptureState | None = None
        self._input_generation = 0
        self._pending_batch: tuple[bytes, CaptureState, int] | None = None
        self._batch_task: asyncio.Task | None = None

    @property
    def busy(self) -> bool:
        return self._capture is not None or self._batch_task is not None

    @property
    def batch_task(self) -> asyncio.Task | None:
        return self._batch_task

    def supersede(self) -> None:
        self.invalidate_batch()

    def cancel_input(self) -> None:
        self.invalidate_batch()
        self._capture = None

    async def _set_status(
        self, state: str, message: str | None = None, capture_id: str | None = None
    ) -> None:
        await self._sink.dispatch(VoiceStatus(state, message, capture_id))

    async def start(self, *, capture_id: str, mime_type: str | None) -> None:
        self._capture = CaptureState(capture_id=str(capture_id), mime_type=mime_type)
        await self._set_status("listening")

    async def stop(self, capture_id: str | None) -> None:
        capture = self._capture
        if capture is None or capture.capture_id != capture_id:
            app_logger.event("capture.stop.unmatched", session_id=self.session_id)
            return
        self._capture = None
        await self._set_status("ready")

    async def recording(self, *, capture_id: str, data: bytes) -> None:
        capture = self._capture
        if capture is None or capture.capture_id != capture_id:
            app_logger.event(
                "audio.utterance.unmatched",
                session_id=self.session_id,
                capture_id=capture_id,
                level=logging.WARNING,
            )
            return
        if len(data) > settings.VOICE_MAX_RECORDING_BYTES:
            self._capture = None
            await self._set_status("ready", message="That recording was too large. Try a shorter recording.")
            return
        self._capture = None
        self._input_generation += 1
        self._pending_batch = (data, capture, self._input_generation)
        if self._batch_task is None or self._batch_task.done():
            self._batch_task = asyncio.create_task(self._batch_loop())

    def invalidate_batch(self) -> None:
        self._input_generation += 1
        self._pending_batch = None

    async def _batch_loop(self) -> None:
        # A native transcription call cannot be stopped mid-inference. Drain it, discard
        # stale results, then process only the newest queued utterance. Keep the
        # socket receive path free for cancellation/reset and avoid piling up jobs.
        try:
            while self._pending_batch is not None and not self._is_closed():
                payload, capture, generation = self._pending_batch
                self._pending_batch = None
                await self._handle_batch_recording(payload, capture, generation)
        finally:
            self._batch_task = None

    async def _handle_batch_recording(self, payload: bytes, capture: CaptureState, generation: int) -> None:
        await self._set_status("transcribing", capture_id=capture.capture_id)
        try:
            result = await self._voice_input.transcribe(
                payload,
                content_type=capture.mime_type,
                session_id=self.session_id,
                capture_id=capture.capture_id,
            )
        except Exception as error:
            if generation != self._input_generation or self._is_closed():
                return
            app_logger.event(
                "stt.batch.failed", session_id=self.session_id, error=str(error), level=logging.WARNING
            )
            await self._set_status(
                "ready",
                message="Transcription could not be completed. Please try again.",
                capture_id=capture.capture_id,
            )
            return
        if generation != self._input_generation or self._is_closed():
            return
        text = result.text.strip()
        if not text:
            await self._set_status(
                "ready",
                message="I didn't catch that — try recording again and speak a little louder.",
                capture_id=capture.capture_id,
            )
            return
        learner_turn_id = str(uuid4())
        await self._sink.dispatch(TranscriptFinal(capture.capture_id, text, learner_turn_id))
        if not await self._commit_user(text):
            return
        await self._start_reply(capture.capture_id)

    async def reset(self) -> None:
        self.supersede()
        self._capture = None

    async def close(self) -> None:
        self.invalidate_batch()
        task = self._batch_task
        try:
            if task is not None and task is not asyncio.current_task():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        finally:
            await self.reset()
