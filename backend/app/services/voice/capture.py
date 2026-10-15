"""Own microphone capture, transcription tasks, and learner-turn finalization."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

from app import settings
from app.contracts import stt as stt_service
from app.contracts.providers import ProviderConfigError, VoiceProviders
from app.contracts.voice import TranscriptFinal, TranscriptPartial, VoiceEventSink, VoiceStatus
from app.lib.logger import app_logger
from app.services.voice.input import VoiceInputService
from app.services.voice.input_state import CaptureState, LearnerTurn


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
        self.sample_rate = settings.VOICE_INPUT_SAMPLE_RATE
        self._deps, self._sink = providers, sink
        self._commit_user, self._start_reply, self._is_closed = commit_user, start_reply, is_closed
        self._voice_input = VoiceInputService(providers.create_batch_stt)
        self._capture: CaptureState | None = None
        self._learner: LearnerTurn | None = None
        self._input_generation = 0
        self._pending_batch: tuple[bytes, CaptureState, int] | None = None
        self._batch_task: asyncio.Task | None = None
        self._live_stt: stt_service.LiveStt | None = None
        self._stt_task: asyncio.Task | None = None
        self._keepalive_task: asyncio.Task | None = None
        self._commit_timeout_task: asyncio.Task | None = None
        self._ignore_from_finalize = False

    @property
    def listening(self) -> bool:
        return self._capture is not None and self._capture.streaming and self._capture.mode == "live"

    @property
    def busy(self) -> bool:
        return self._capture is not None or self._batch_task is not None

    @property
    def batch_task(self) -> asyncio.Task | None:
        return self._batch_task

    def supersede(self) -> None:
        self.invalidate_batch()
        self._learner = None

    def cancel_input(self) -> None:
        self.invalidate_batch()
        self._capture = None

    async def _set_status(
        self, state: str, message: str | None = None, capture_id: str | None = None
    ) -> None:
        await self._sink.dispatch(VoiceStatus(state, message, capture_id))

    async def start(self, *, capture_id: str, mode: str, mime_type: str | None) -> None:
        if mode == "live":
            if not self._deps.live_stt_available():
                await self._set_status(
                    "ready",
                    message="Live voice input is not available with this server configuration. "
                    "Use recorded messages or typed text.",
                )
                return
            try:
                await self._ensure_live_stt()
            except (stt_service.SttConfigError, stt_service.SttConnectionError, ProviderConfigError):
                await self._set_status(
                    "ready", message="Live transcription is unavailable. Please try again."
                )
                return
            self._capture = CaptureState(
                capture_id=str(capture_id),
                mode="live",
                sample_rate=self.sample_rate,
                streaming=True,
                last_frame_at=time.monotonic(),
            )
            self._ignore_from_finalize = False
            await self._set_status("listening")
        else:
            self._capture = CaptureState(
                capture_id=str(capture_id),
                mode="batch",
                mime_type=mime_type,
            )
            await self._set_status("listening")

    async def stop(self, capture_id: str | None) -> None:
        capture = self._capture
        if capture is None or capture.capture_id != capture_id:
            app_logger.event("capture.stop.unmatched", session_id=self.session_id)
            return
        capture.streaming = False
        if capture.mode == "live":
            await self._finalize_learner_turn("capture_stop")
        self._capture = None
        await self._set_status("ready")

    async def audio(self, *, capture_id: str, sequence: int, sample_offset: int, data: bytes) -> None:
        capture = self._capture
        if (
            capture is None
            or capture.mode != "live"
            or capture.capture_id != capture_id
            or not capture.streaming
        ):
            app_logger.event(
                "audio.frame.late",
                session_id=self.session_id,
                capture_id=capture_id,
                level=logging.DEBUG,
            )
            return
        if self._live_stt is None:
            return
        if sequence <= capture.last_sequence:
            app_logger.event("audio.frame.out_of_order", session_id=self.session_id, sequence=sequence)
            return
        capture.last_sequence = sequence
        capture.last_sample_offset = sample_offset + len(data) // 2
        capture.last_frame_at = time.monotonic()
        try:
            await self._live_stt.send_audio(data)
        except Exception as error:
            app_logger.event(
                "stt.send.failed", session_id=self.session_id, error=str(error), level=logging.WARNING
            )
            await self._on_live_stt_lost("the live transcription connection failed")
            return
        learner = self._learner
        if learner is not None and (
            time.monotonic() - learner.started_at > settings.VOICE_MAX_UTTERANCE_SECONDS
        ):
            await self._set_status(
                "listening",
                message="That was a long turn; sending what I have so far.",
            )
            await self.commit()

    async def recording(self, *, capture_id: str, data: bytes) -> None:
        capture = self._capture
        if capture is None or capture.mode != "batch" or capture.capture_id != capture_id:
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
        # A native Whisper call cannot be stopped mid-inference. Drain it, discard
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

    async def commit(self) -> None:
        learner = self._learner
        capture = self._capture
        if learner is None or not learner.draft:
            await self._set_status("listening" if self.listening else "ready")
            return
        if (
            capture is not None
            and capture.mode == "live"
            and capture.streaming
            and self._live_stt is not None
        ):
            learner.commit_requested = True
            with contextlib.suppress(Exception):
                await self._live_stt.finalize()
            await self._cancel_commit_timeout()
            self._commit_timeout_task = asyncio.create_task(self._commit_timeout(learner.turn_id))
            return
        await self._finalize_learner_turn("commit")

    async def _commit_timeout(self, learner_turn_id: str) -> None:
        await asyncio.sleep(settings.VOICE_STT_FINALIZE_TIMEOUT_SECONDS)
        learner = self._learner
        if learner is not None and learner.turn_id == learner_turn_id and not learner.finalizing:
            await self._finalize_learner_turn("commit_timeout")

    async def _finalize_learner_turn(self, reason: str) -> None:
        learner = self._learner
        if learner is None or learner.finalizing:
            return
        learner.finalizing = True
        text = learner.draft
        learner_turn_id = learner.turn_id
        self._learner = None
        await self._cancel_commit_timeout()
        if learner.commit_requested:
            self._ignore_from_finalize = True
        await self._sink.dispatch(TranscriptFinal(None, text, learner_turn_id, reason))
        app_logger.event(
            "stt.turn.finalized",
            session_id=self.session_id,
            turn_id=learner_turn_id,
            reason=reason,
            chars=len(text),
        )
        if not text:
            await self._set_status("listening" if self.listening else "ready")
            return
        if not await self._commit_user(text):
            return
        await self._start_reply(None)

    def _ensure_learner_turn(self) -> LearnerTurn:
        if self._learner is None:
            self._learner = LearnerTurn(
                turn_id=str(uuid4()),
                capture_id=self._capture.capture_id if self._capture is not None else None,
                started_at=time.monotonic(),
            )
        return self._learner

    # ------------------------------------------------------------------
    # Live STT events
    # ------------------------------------------------------------------

    async def _ensure_live_stt(self) -> stt_service.LiveStt:
        if self._live_stt is not None and self._stt_task is not None and not self._stt_task.done():
            return self._live_stt
        stt = self._deps.create_live_stt(self.sample_rate)
        await stt.connect()
        self._live_stt = stt
        self._stt_task = asyncio.create_task(self._stt_loop(stt))
        self._keepalive_task = asyncio.create_task(self._keepalive_loop(stt))
        return stt

    async def _keepalive_loop(self, stt: stt_service.LiveStt) -> None:
        try:
            while True:
                await asyncio.sleep(8)
                await stt.keepalive()
        except asyncio.CancelledError:
            return
        except Exception as error:
            app_logger.event(
                "stt.keepalive.failed", session_id=self.session_id, error=str(error), level=logging.DEBUG
            )

    async def _stt_loop(self, stt: stt_service.LiveStt) -> None:
        try:
            async for event in stt.events():
                await self._handle_stt_event(event)
        except asyncio.CancelledError:
            return
        except Exception as error:
            app_logger.event(
                "stt.loop.failed", session_id=self.session_id, error=str(error), level=logging.WARNING
            )

    async def _handle_stt_event(self, event: stt_service.LiveSttEvent) -> None:
        if isinstance(event, stt_service.SttSpeechStarted):
            self._ignore_from_finalize = False
            app_logger.event("stt.speech.started", session_id=self.session_id, stream_time=event.timestamp)
            if self.listening and self._learner is None:
                self._ensure_learner_turn()
        elif isinstance(event, stt_service.SttInterim):
            self._ignore_from_finalize = False
            if not self.listening:
                return
            learner = self._ensure_learner_turn()
            learner.interim = event.text
            await self._send_transcript_partial(learner)
        elif isinstance(event, stt_service.SttSegmentFinal):
            if event.from_finalize and self._learner is None and self._ignore_from_finalize:
                app_logger.event("stt.finalize.late_segment", session_id=self.session_id)
                return
            if not self.listening and not (self._learner is not None and event.from_finalize):
                return
            learner = self._ensure_learner_turn()
            if not learner.finalized or learner.finalized[-1] != event.text:
                learner.finalized.append(event.text)
            learner.interim = ""
            await self._send_transcript_partial(learner)
            if event.speech_final or (event.from_finalize and learner.commit_requested):
                await self._finalize_learner_turn("endpoint" if event.speech_final else "commit")
        elif isinstance(event, stt_service.SttUtteranceEnd):
            app_logger.event(
                "stt.utterance.end", session_id=self.session_id, last_word_end=event.last_word_end
            )
            learner = self._learner
            if learner is not None and not learner.finalizing and learner.draft:
                await self._finalize_learner_turn("utterance_end")
        elif isinstance(event, stt_service.SttErrorEvent):
            app_logger.event(
                "stt.provider_error", session_id=self.session_id, message=event.message, level=logging.WARNING
            )
            await self._set_status(
                "listening", message="Transcription encountered a provider error. Please try again."
            )
        elif isinstance(event, stt_service.SttClosed):
            app_logger.event(
                "stt.closed", session_id=self.session_id, reason=event.reason, level=logging.WARNING
            )
            await self._on_live_stt_lost("live transcription disconnected")

    async def _send_transcript_partial(self, learner: LearnerTurn) -> None:
        await self._sink.dispatch(TranscriptPartial(learner.turn_id, learner.draft))

    async def _on_live_stt_lost(self, reason: str) -> None:
        if self._live_stt is None:
            return
        await self._close_live_stt()
        capture = self._capture
        if capture is not None and capture.mode == "live":
            capture.streaming = False
        if self._learner is not None and self._learner.draft:
            await self._finalize_learner_turn("stt_lost")
        else:
            status = "listening" if self.listening else "ready"
            await self._set_status(
                status, message=f"Voice input stopped: {reason}. Start the voice session again to continue."
            )

    async def _close_live_stt(self) -> None:
        stt, self._live_stt = self._live_stt, None
        tasks = [
            task
            for task in (self._stt_task, self._keepalive_task)
            if task is not None and task is not asyncio.current_task()
        ]
        self._stt_task = self._keepalive_task = None
        for task in tasks:
            task.cancel()
        try:
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            if stt is not None:
                await stt.close()

    async def _cancel_commit_timeout(self) -> None:
        task, self._commit_timeout_task = self._commit_timeout_task, None
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def reset(self) -> None:
        self.supersede()
        self._capture = None
        self._ignore_from_finalize = False
        try:
            await self._cancel_commit_timeout()
        finally:
            await self._close_live_stt()

    async def close(self) -> None:
        self.invalidate_batch()
        task = self._batch_task
        try:
            if task is not None and task is not asyncio.current_task():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        finally:
            await self.reset()
