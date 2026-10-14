"""Route WebSocket commands and manage capture, input, and session lifecycle.

VoiceTurnService owns reply generation, speech coordination, cancellation, and
history commit rules. VoiceEventDispatcher maps its domain events to the wire.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from app.domain.voice_input import CaptureState, LearnerTurn

from app.lib import protocol
from app import settings
from app.observability import log_event
from app.lib.socket_writer import SocketWriter
from app.controllers.performance_tracker import PerformanceTracker
from app.controllers.session_registry import SessionRegistry, SESSIONS
from app.controllers.voice_event_dispatcher import VoiceEventDispatcher
from app.lib.logger import app_logger
from app.lib.protocol import ProtocolError
from app.services import dependencies
from app.services import stt as stt_service
from app.services.conversation_store import ConversationStore
from app.services.performance_evaluator import PerformanceEvaluator
from app.services.voice_turn import VoiceTurnService
from app.services.voice_input import VoiceInputService
from app.services.session_persistence import DurationError, PersistenceError, SessionPersistence, validate_duration
from app.services.vocabulary import VocabularyStore
from app.services.vocabulary_context import ActiveVocabularyContext

logger = app_logger

class VoiceSession:
    def __init__(
        self,
        *,
        session_id: str,
        writer: SocketWriter,
        deps: dependencies.VoiceDeps,
        close_socket: Callable[[], Awaitable[None]],
        resume_token: str | None = None,
        history: list[dict[str, str]] | None = None,
        registry: SessionRegistry | None = None,
        persistence: SessionPersistence | None = None,
        vocabulary: VocabularyStore | None = None,
    ) -> None:
        self.session_id = session_id
        self.resume_token = resume_token or protocol.new_id()
        self._database_session_id = session_id
        self._persistence = persistence
        self.conversations = ConversationStore(
            history, max_messages=settings.LLM_MAX_HISTORY,
            persist_message=self._persist_message if persistence is not None else None,
        )
        self._registry = registry or SESSIONS
        self.started = False
        self.closed = False
        self._disconnected = False
        self.started_event = asyncio.Event()

        self._writer = writer
        self._dispatcher = VoiceEventDispatcher(session_id, writer)
        self._deps = deps
        self._voice_input = VoiceInputService(deps.create_batch_stt)
        self._close_socket = close_socket
        self._input_sample_rate = settings.VOICE_INPUT_SAMPLE_RATE
        self._capture: CaptureState | None = None
        self._input_generation = 0
        self._pending_batch = None
        self._batch_task: asyncio.Task | None = None
        self._learner: LearnerTurn | None = None
        self._live_stt: stt_service.LiveStt | None = None
        self._stt_task: asyncio.Task | None = None
        self._keepalive_task: asyncio.Task | None = None
        self._commit_timeout_task: asyncio.Task | None = None
        self._turns = VoiceTurnService(
            session_id=session_id, deps=deps, sink=self._dispatcher,
            conversations=self.conversations, is_listening=self._capture_streaming,
            request_close=self.request_close,
            context=ActiveVocabularyContext(vocabulary).messages if vocabulary is not None else None,
        )
        self._performance = (
            PerformanceTracker(persistence=persistence, evaluator=PerformanceEvaluator(deps.create_llm()),
                               send=self._send_performance, send_failed=self._send_performance_failed,
                               is_open=lambda: self._performance_target() is not None)
            if persistence is not None else None
        )
        self._ignore_from_finalize = False
        self._last_activity = time.monotonic()
        self._idle_task = asyncio.create_task(self._idle_loop())
        self._start_timeout_task = asyncio.create_task(self._start_timeout_loop())

    # ------------------------------------------------------------------
    # Inbound events
    # ------------------------------------------------------------------

    async def handle_text(self, raw: str) -> None:
        self._touch()
        try:
            payload = json.loads(raw)
        except ValueError:
            await self._send_status("ready", message="Invalid message format.")
            return
        if not isinstance(payload, dict) or not isinstance(payload.get("type"), str):
            await self._send_status("ready", message="Invalid message format.")
            return
        await self.handle_event(payload)

    async def handle_event(self, payload: dict) -> None:
        kind = payload["type"]
        if kind == "session.start":
            await self._handle_session_start(payload)
            return
        if kind == "session.duration.update":
            await self._handle_duration(payload)
            return
        if not self.started:
            await self._send_session_error(
                "not_started", "Send session.start before any other event.", close=False
            )
            return
        if kind == "capture.start":
            await self._handle_capture_start(payload)
        elif kind == "capture.stop":
            await self._handle_capture_stop(payload)
        elif kind == "input.commit":
            await self._handle_input_commit()
        elif kind == "user.text":
            await self._handle_user_text(payload)
        elif kind == "turn.cancel":
            await self._handle_turn_cancel(payload)
        elif kind == "input.cancel":
            self._invalidate_batch()
            self._capture = None
            await self._turns.cancel("learner_speaking")
        elif kind == "preferences.update":
            await self._handle_preferences(payload)
        elif kind == "session.ping":
            self._touch()
        elif kind in ("playback.started", "playback.progress", "playback.ended"):
            await self._handle_playback(payload)
        elif kind == "session.reset":
            await self._handle_reset(payload)
        elif kind == "session.stop":
            await self._handle_stop(payload)
        else:
            log_event("session.event.unknown", session_id=self.session_id, kind=kind)

    async def handle_binary(self, data: bytes) -> None:
        self._touch()
        try:
            frame = protocol.decode_audio_frame(data)
        except ProtocolError as error:
            await self._send_status("ready", message=f"Malformed audio frame: {error}")
            return
        if frame.kind == protocol.KIND_CAPTURE_AUDIO:
            await self._handle_capture_audio(frame)
        elif frame.kind == protocol.KIND_UTTERANCE_AUDIO:
            await self._handle_utterance_audio(frame)
        else:
            log_event(
                "audio.frame.unexpected_kind",
                session_id=self.session_id,
                kind=frame.kind,
                level=logging.WARNING,
            )

    async def _handle_session_start(self, payload: dict) -> None:
        if self.started:
            await self._send_session_error("already_started", "This session has already started.", close=False)
            return
        version = payload.get("protocol_version")
        if version != protocol.PROTOCOL_VERSION:
            await self._send_session_error(
                "protocol_version",
                f"protocol_version {version!r} is not supported; this server speaks version "
                f"{protocol.PROTOCOL_VERSION}.",
                close=True,
            )
            return
        restored = False
        resume_token = payload.get("resume_token")
        if isinstance(resume_token, str) and resume_token:
            snapshot = self._registry.conversations.claim_snapshot(resume_token)
            if snapshot is not None:
                self.conversations.restore(snapshot.history)
                self._database_session_id = snapshot.database_session_id or self.session_id
                restored = True
        if not restored and payload.get("database_session_id") is not None:
            database_session_id = payload.get("database_session_id")
            try:
                self._database_session_id = str(uuid.UUID(database_session_id))
            except (AttributeError, ValueError, TypeError):
                await self._send_session_error(
                    "database_session_id", "database_session_id must be a valid UUID.", close=False
                )
                return
        preferences = payload.get("preferences") if isinstance(payload.get("preferences"), dict) else {}
        self._turns.speech_speed = speech_speed(preferences.get("speech_speed"))
        client_capabilities = payload.get("capabilities") if isinstance(payload.get("capabilities"), dict) else {}
        # Visual cards are only prompted for clients that can render them.
        self._turns.ui_cards = client_capabilities.get("ui_cards") is True
        input_config = payload.get("input") if isinstance(payload.get("input"), dict) else {}
        encoding = input_config.get("encoding") or "pcm_s16le"
        sample_rate = input_config.get("sample_rate")
        if encoding == "pcm_s16le" and sample_rate in settings.SUPPORTED_INPUT_SAMPLE_RATES:
            self._input_sample_rate = int(sample_rate)
        else:
            self._input_sample_rate = settings.VOICE_INPUT_SAMPLE_RATE
        if self._persistence is not None and not await self._registry.claim_timing(self):
            await self._send_session_error(
                "session_in_use", "This session is already open in another tab. Close it before reconnecting.",
                close=True,
            )
            return
        try:
            tts = await self._turns.ensure_tts()
        except Exception as error:
            await self._send_session_error("tts", str(error), close=True)
            return
        performance = None
        duration_seconds = 0
        if self._persistence is not None:
            try:
                saved_history = await self._persistence.start(
                    uuid.UUID(self._database_session_id), history_limit=settings.LLM_MAX_HISTORY)
                duration_seconds = await self._persistence.duration(uuid.UUID(self._database_session_id))
                if not restored and saved_history:
                    self.conversations.restore(saved_history)
                    restored = True
            except PersistenceError as error:
                await self._send_session_error("database", str(error), close=True)
                return
            performance = await self._restore_performance()
        self.started = True
        self.started_event.set()
        if self._start_timeout_task is not None:
            self._start_timeout_task.cancel()
            self._start_timeout_task = None
        await self._writer.send_control(
            protocol.event(
                "session.ready",
                session_id=self.session_id,
                database_session_id=self._database_session_id,
                duration_seconds=duration_seconds,
                resume_token=self.resume_token,
                performance_cadence=(
                    {"every": settings.PERFORMANCE_EVERY_LEARNER_MESSAGES, "window": settings.PERFORMANCE_WINDOW}
                    if self._performance is not None else None
                ),
                input={"encoding": "pcm_s16le", "sample_rate": self._input_sample_rate},
                output={"encoding": "pcm_s16le", "sample_rate": tts.sample_rate, "channels": 1},
                capabilities={
                    "live_stt": bool(self._deps.live_stt_available()),
                    "batch_stt": bool(self._deps.batch_stt_available()),
                    "active_time": self._persistence is not None,
                    "ui_cards": self._turns.ui_cards,
                },
                restored=restored,
                performance=performance,
                history=(
                    [_client_message(m) for m in self.history]
                    if restored
                    else None
                ),
            )
        )
        log_event(
            "session.ready",
            session_id=self.session_id,
            restored=restored,
            input_sample_rate=self._input_sample_rate,
            output_sample_rate=tts.sample_rate,
        )

    # ------------------------------------------------------------------
    # Capture and learner turns
    # ------------------------------------------------------------------

    async def _handle_capture_start(self, payload: dict) -> None:
        capture_id = payload.get("capture_id")
        mode = payload.get("mode") or "live"
        if not _is_uuid(capture_id) or mode not in ("live", "batch"):
            await self._send_status("ready", message="capture.start needs a capture_id UUID and a valid mode.")
            return
        if mode == "live":
            if not self._deps.live_stt_available():
                await self._send_status(
                    "ready",
                    message="Live voice input is not available with this server configuration. "
                    "Use recorded messages or typed text.",
                )
                return
            try:
                await self._ensure_live_stt()
            except (stt_service.SttConfigError, stt_service.SttConnectionError, dependencies.ProviderConfigError) as error:
                await self._send_status("ready", message=str(error))
                return
            self._capture = CaptureState(
                capture_id=str(capture_id),
                mode="live",
                sample_rate=self._input_sample_rate,
                streaming=True,
                last_frame_at=time.monotonic(),
            )
            self._ignore_from_finalize = False
            await self._set_status("listening")
        else:
            self._capture = CaptureState(
                capture_id=str(capture_id),
                mode="batch",
                mime_type=_safe_mime_type(payload.get("mime_type")),
            )
            await self._set_status("listening")

    async def _handle_capture_stop(self, payload: dict) -> None:
        capture_id = payload.get("capture_id")
        capture = self._capture
        if capture is None or capture.capture_id != capture_id:
            log_event("capture.stop.unmatched", session_id=self.session_id)
            return
        capture.streaming = False
        if capture.mode == "live":
            await self._finalize_learner_turn("capture_stop")
        self._capture = None
        await self._set_status("ready")

    async def _handle_capture_audio(self, frame: protocol.AudioFrame) -> None:
        capture = self._capture
        if (
            capture is None
            or capture.mode != "live"
            or capture.capture_id != frame.stream_id
            or not capture.streaming
        ):
            log_event(
                "audio.frame.late",
                session_id=self.session_id,
                capture_id=frame.stream_id,
                level=logging.DEBUG,
            )
            return
        if self._live_stt is None:
            return
        if frame.sequence <= capture.last_sequence:
            log_event("audio.frame.out_of_order", session_id=self.session_id, sequence=frame.sequence)
            return
        capture.last_sequence = frame.sequence
        capture.last_sample_offset = frame.sample_offset + len(frame.payload) // 2
        capture.last_frame_at = time.monotonic()
        try:
            await self._live_stt.send_audio(frame.payload)
        except Exception as error:
            log_event("stt.send.failed", session_id=self.session_id, error=str(error), level=logging.WARNING)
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
            await self._handle_input_commit()

    async def _handle_utterance_audio(self, frame: protocol.AudioFrame) -> None:
        capture = self._capture
        if capture is None or capture.mode != "batch" or capture.capture_id != frame.stream_id:
            log_event(
                "audio.utterance.unmatched",
                session_id=self.session_id,
                capture_id=frame.stream_id,
                level=logging.WARNING,
            )
            return
        if len(frame.payload) > settings.VOICE_MAX_RECORDING_BYTES:
            self._capture = None
            await self._set_status(
                "ready", message="That recording was too large. Try a shorter recording."
            )
            return
        self._capture = None
        self._input_generation += 1
        self._pending_batch = (frame.payload, capture, self._input_generation)
        if self._batch_task is None or self._batch_task.done():
            self._batch_task = asyncio.create_task(self._batch_loop())

    def _invalidate_batch(self) -> None:
        self._input_generation += 1
        self._pending_batch = None

    async def _batch_loop(self) -> None:
        # A native Whisper call cannot be stopped mid-inference. Drain it, discard
        # stale results, then process only the newest queued utterance. Keep the
        # socket receive path free for cancellation/reset and avoid piling up jobs.
        try:
            while self._pending_batch is not None and not self.closed:
                payload, capture, generation = self._pending_batch
                self._pending_batch = None
                await self._handle_batch_recording(payload, capture, generation)
        finally:
            self._batch_task = None

    async def _handle_batch_recording(self, payload: bytes, capture: CaptureState, generation: int) -> None:
        await self._set_status("transcribing", capture_id=capture.capture_id)
        try:
            result = await self._voice_input.transcribe(
                payload, content_type=capture.mime_type,
                session_id=self.session_id, capture_id=capture.capture_id,
            )
        except Exception as error:
            if generation != self._input_generation or self.closed:
                return
            log_event("stt.batch.failed", session_id=self.session_id, error=str(error), level=logging.WARNING)
            await self._set_status("ready", message=str(error), capture_id=capture.capture_id)
            return
        if generation != self._input_generation or self.closed:
            return
        text = result.text.strip()
        if not text:
            await self._set_status(
                "ready",
                message="I didn't catch that — try recording again and speak a little louder.",
                capture_id=capture.capture_id,
            )
            return
        learner_turn_id = protocol.new_id()
        await self._writer.send_control(
            protocol.event(
                "transcript.final", session_id=self.session_id, turn_id=learner_turn_id,
                text=text, capture_id=capture.capture_id,
            )
        )
        if not await self._commit_user(text):
            return
        await self._turns.start(input_id=capture.capture_id)

    async def _handle_input_commit(self) -> None:
        learner = self._learner
        capture = self._capture
        if learner is None or not learner.draft:
            await self._set_status("listening" if self._capture_streaming() else "ready")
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
            if self._commit_timeout_task is not None:
                self._commit_timeout_task.cancel()
            self._commit_timeout_task = asyncio.create_task(
                self._commit_timeout(learner.turn_id)
            )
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
        if self._commit_timeout_task is not None:
            self._commit_timeout_task.cancel()
            self._commit_timeout_task = None
        if learner.commit_requested:
            self._ignore_from_finalize = True
        await self._writer.send_control(
            protocol.event(
                "transcript.final",
                session_id=self.session_id,
                turn_id=learner_turn_id,
                text=text,
                reason=reason,
            )
        )
        log_event(
            "stt.turn.finalized",
            session_id=self.session_id,
            turn_id=learner_turn_id,
            reason=reason,
            chars=len(text),
        )
        if not text:
            await self._set_status("listening" if self._capture_streaming() else "ready")
            return
        if not await self._commit_user(text):
            return
        await self._turns.start()

    def _ensure_learner_turn(self) -> LearnerTurn:
        if self._learner is None:
            self._learner = LearnerTurn(
                turn_id=protocol.new_id(),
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
        stt = self._deps.create_live_stt(self._input_sample_rate)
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
            log_event("stt.keepalive.failed", session_id=self.session_id, error=str(error), level=logging.DEBUG)

    async def _stt_loop(self, stt: stt_service.LiveStt) -> None:
        try:
            async for event in stt.events():
                await self._handle_stt_event(event)
        except asyncio.CancelledError:
            return
        except Exception as error:
            log_event("stt.loop.failed", session_id=self.session_id, error=str(error), level=logging.WARNING)

    async def _handle_stt_event(self, event: stt_service.LiveSttEvent) -> None:
        if isinstance(event, stt_service.SttSpeechStarted):
            self._ignore_from_finalize = False
            log_event("stt.speech.started", session_id=self.session_id, stream_time=event.timestamp)
            if self._capture_streaming() and self._learner is None:
                self._ensure_learner_turn()
        elif isinstance(event, stt_service.SttInterim):
            self._ignore_from_finalize = False
            if not self._capture_streaming():
                return
            learner = self._ensure_learner_turn()
            learner.interim = event.text
            await self._send_transcript_partial(learner)
        elif isinstance(event, stt_service.SttSegmentFinal):
            if event.from_finalize and self._learner is None and self._ignore_from_finalize:
                log_event("stt.finalize.late_segment", session_id=self.session_id)
                return
            if not self._capture_streaming() and not (self._learner is not None and event.from_finalize):
                return
            learner = self._ensure_learner_turn()
            if not learner.finalized or learner.finalized[-1] != event.text:
                learner.finalized.append(event.text)
            learner.interim = ""
            await self._send_transcript_partial(learner)
            if event.speech_final or (event.from_finalize and learner.commit_requested):
                await self._finalize_learner_turn("endpoint" if event.speech_final else "commit")
        elif isinstance(event, stt_service.SttUtteranceEnd):
            log_event("stt.utterance.end", session_id=self.session_id, last_word_end=event.last_word_end)
            learner = self._learner
            if learner is not None and not learner.finalizing and learner.draft:
                await self._finalize_learner_turn("utterance_end")
        elif isinstance(event, stt_service.SttErrorEvent):
            log_event("stt.provider_error", session_id=self.session_id, message=event.message, level=logging.WARNING)
            await self._set_status("listening", message=f"Transcription warning: {event.message}")
        elif isinstance(event, stt_service.SttClosed):
            log_event("stt.closed", session_id=self.session_id, reason=event.reason, level=logging.WARNING)
            await self._on_live_stt_lost("live transcription disconnected")

    async def _send_transcript_partial(self, learner: LearnerTurn) -> None:
        await self._writer.send_control(
            protocol.event(
                "transcript.partial",
                session_id=self.session_id,
                turn_id=learner.turn_id,
                text=learner.draft,
            ),
            droppable=True,
        )

    async def _on_live_stt_lost(self, reason: str) -> None:
        if self._live_stt is None:
            return
        stt, self._live_stt = self._live_stt, None
        if self._keepalive_task is not None:
            self._keepalive_task.cancel()
            self._keepalive_task = None
        if self._stt_task is not None and not self._stt_task.done():
            self._stt_task.cancel()
        self._stt_task = None
        with contextlib.suppress(Exception):
            await stt.close()
        capture = self._capture
        if capture is not None and capture.mode == "live":
            capture.streaming = False
        if self._learner is not None and self._learner.draft:
            await self._finalize_learner_turn("stt_lost")
        else:
            status = "listening" if self._capture_streaming() else "ready"
            await self._set_status(status, message=f"Voice input stopped: {reason}. Start the voice session again to continue.")

    async def _handle_preferences(self, payload: dict) -> None:
        speed = speech_speed(payload.get("speech_speed"))
        if speed is None:
            await self._send_session_error(
                "preferences",
                f"speech_speed must be a number from {settings.SPEECH_SPEED_MIN} to {settings.SPEECH_SPEED_MAX}.",
                close=False,
            )
            return
        self._turns.speech_speed = speed

    async def _handle_turn_cancel(self, payload: dict) -> None:
        turn = self._turns.active_turn
        if turn is None or (payload.get("turn_id") and payload["turn_id"] != turn.turn_id):
            log_event("turn.cancel.unmatched", session_id=self.session_id)
            return
        await self._turns.cancel("client_request")

    # ------------------------------------------------------------------
    # History and text input
    # ------------------------------------------------------------------

    async def _persist_message(self, role: str, content: str, *, parts: list[dict] | None = None) -> None:
        if parts:
            await self._persistence.append_message(uuid.UUID(self._database_session_id), role, content, parts)
        else:
            await self._persistence.append_message(uuid.UUID(self._database_session_id), role, content)

    async def _commit_user(self, text: str) -> bool:
        try:
            await self.conversations.commit("user", text)
        except PersistenceError as error:
            await self._send_status("ready", message=str(error))
            return False
        if self._performance is not None:
            self._performance.on_learner_message()
        return True

    # ------------------------------------------------------------------
    # Performance evaluation
    # ------------------------------------------------------------------

    async def _restore_performance(self) -> dict | None:
        """Resume the evaluation cadence; performance must never block a session."""
        database_id = uuid.UUID(self._database_session_id)
        try:
            performance, pending = await self._persistence.performance_state(database_id)
        except PersistenceError:
            performance, pending = None, 0
        self._performance.restore(database_id, pending)
        return performance.to_json() if performance is not None else None

    @property
    def database_session_id(self) -> str:
        return self._database_session_id

    def _performance_target(self) -> VoiceSession | None:
        """This socket, or the one that replaced it after a reconnect mid-evaluation."""
        if not self.closed:
            return self
        return self._registry.live_for_database(self._database_session_id)

    async def _send_performance(self, performance: dict) -> None:
        if target := self._performance_target():
            await target._writer.send_control(
                protocol.event("performance.updated", session_id=target.session_id, performance=performance)
            )

    async def _send_performance_failed(self) -> None:
        if target := self._performance_target():
            await target._writer.send_control(protocol.event("performance.failed", session_id=target.session_id))

    @property
    def history(self) -> list[dict[str, str]]:
        """Compatibility view; conversation state is owned by ConversationStore."""
        return self.conversations.snapshot()

    async def _handle_user_text(self, payload: dict) -> None:
        text = payload.get("text")
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= settings.VOICE_MAX_TEXT_CHARS:
            await self._send_status(
                "ready",
                message=f"Send a text message between 1 and {settings.VOICE_MAX_TEXT_CHARS} characters.",
            )
            return
        value = text.strip()
        # Typed input supersedes any pending voice utterance for the same turn.
        self._invalidate_batch()
        self._learner = None
        if not await self._commit_user(value):
            return
        await self._turns.start(input_id=payload.get("request_id"))

    # ------------------------------------------------------------------
    # Playback reports, reset, stop, idle
    # ------------------------------------------------------------------

    async def _handle_playback(self, payload: dict) -> None:
        log_event(
            f"playback.{payload['type'].split('.', 1)[1]}",
            session_id=self.session_id,
            turn_id=payload.get("turn_id"),
            played_ms=payload.get("played_ms"),
            client_ts_ms=payload.get("client_ts_ms"),
        )

    async def _duration_error(self, code: str, message: str) -> None:
        await self._writer.send_control(protocol.event(
            "session.duration.error", session_id=self.session_id,
            database_session_id=self._database_session_id, code=code, message=message,
        ))

    def _validate_timing(self, payload: dict, *, final: bool = False) -> int | None:
        if not self.started or self.closed or self._persistence is None:
            raise DurationError("Active time requires a started, active practice session.")
        # Older stop/reset clients omit the optional final total and identifiers.
        if final and "duration_seconds" not in payload:
            return None
        if (payload.get("session_id") != self.session_id or
                payload.get("database_session_id") != self._database_session_id or
                payload.get("protocol_version") != protocol.PROTOCOL_VERSION):
            raise DurationError("The timing event does not match this practice session.")
        return validate_duration(payload.get("duration_seconds"))

    async def _save_duration(self, payload: dict, *, final: bool = False) -> bool:
        try:
            total = self._validate_timing(payload, final=final)
        except DurationError as error:
            await self._duration_error("invalid_timing", str(error))
            return False
        async with self._registry.timing_writer(self) as owns_writer:
            if not owns_writer:
                await self._duration_error("writer_lost", "This socket no longer owns practice timing. Reconnect to continue.")
                return False
            try:
                identity = uuid.UUID(self._database_session_id)
                if final:
                    # Omission preserves compatibility with older clients.
                    saved = (await self._persistence.complete(identity) if total is None
                             else await self._persistence.complete(identity, total))
                else:
                    saved = await self._persistence.update_duration(identity, total)
            except PersistenceError as error:
                await self._duration_error("session_inactive" if isinstance(error, DurationError) else "database", str(error))
                return False
            await self._writer.send_control(protocol.event(
                "session.duration.saved", session_id=self.session_id,
                database_session_id=self._database_session_id, duration_seconds=saved,
                **({"final": True, "action": payload["type"]} if final else {}),
            ))
        return True

    async def _handle_duration(self, payload: dict) -> None:
        await self._save_duration(payload)

    async def _prepare_completion(self, payload: dict) -> bool:
        if self._persistence is not None:
            try:
                self._validate_timing(payload, final=True)
            except DurationError as error:
                await self._duration_error("invalid_timing", str(error))
                return False
        # Interrupted tutor text must commit before its parent becomes completed.
        self._invalidate_batch()
        await self._turns.cancel(payload["type"].split(".")[1])
        return True

    async def _handle_reset(self, payload: dict) -> None:
        if not await self._prepare_completion(payload):
            return
        if self._persistence is not None and not await self._save_duration(payload, final=True):
            return
        await self._registry.release_timing(self)
        self._registry.conversations.discard(self.resume_token)
        self._learner = None
        self._capture = None
        self._ignore_from_finalize = False
        await self._close_live_stt()
        await self._turns.drop_tts()
        self.conversations.clear()
        self._database_session_id = protocol.new_id()
        self.resume_token = protocol.new_id()
        if self._performance is not None:
            self._performance.cancel()
            self._performance.restore(uuid.UUID(self._database_session_id), 0)
        await self._set_status("ready")
        # Reset starts a distinct durable session and delivers its own baseline.
        self.started = False
        await self._handle_session_start({"protocol_version": protocol.PROTOCOL_VERSION,
                                          "input": {"encoding": "pcm_s16le", "sample_rate": self._input_sample_rate}})
        log_event("session.reset", session_id=self.session_id)

    async def _handle_stop(self, payload: dict) -> None:
        if not await self._prepare_completion(payload):
            return
        if self._persistence is not None and not await self._save_duration(payload, final=True):
            return
        await self._writer.drain()
        log_event("session.stopped", session_id=self.session_id)
        await self._shutdown(reason="session_stop", keep_history=False)
        self.closed = True
        await self._registry.release_timing(self)
        self._registry.conversations.discard(self.resume_token)
        with contextlib.suppress(Exception):
            await self._close_socket()

    async def _start_timeout_loop(self) -> None:
        try:
            await asyncio.sleep(settings.VOICE_PROTOCOL_START_TIMEOUT_SECONDS)
            if not self.started and not self.closed:
                await self._send_session_error(
                    "start_timeout",
                    "No session.start was received in time. Reconnect and start a session.",
                    close=True,
                )
        except asyncio.CancelledError:
            return

    async def _idle_loop(self) -> None:
        try:
            while not self.closed:
                await asyncio.sleep(5)
                if self._turns.active_turn is not None or self._capture is not None or self._batch_task is not None:
                    continue
                if time.monotonic() - self._last_activity < settings.VOICE_SESSION_IDLE_TIMEOUT_SECONDS:
                    continue
                log_event("session.idle_timeout", session_id=self.session_id)
                # The client shows its own reconnect prompt when the socket closes.
                await self._set_status("ready")
                # Let the status frame reach the client before the close frame.
                with contextlib.suppress(Exception):
                    await self._writer.drain()
                await self.request_close()
                return
        except asyncio.CancelledError:
            return

    async def request_close(self) -> None:
        self.closed = True
        await self._registry.release_timing(self)
        with contextlib.suppress(Exception):
            await self._close_socket()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def on_disconnect(self) -> None:
        if self._disconnected:
            return
        self._disconnected = True
        self.closed = True
        await self._registry.release_timing(self)
        # Reconnection can happen while provider cleanup is still awaiting I/O.
        if self.history:
            self._registry.conversations.store(self.resume_token, self.history,
                                               database_session_id=self._database_session_id)
        await self._shutdown(reason="disconnect", keep_history=True)
        self._registry.conversations.refresh(self.resume_token, self.history)

    async def _shutdown(self, *, reason: str, keep_history: bool) -> None:
        self._invalidate_batch()
        if self._batch_task is not None:
            self._batch_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._batch_task
        for task in (self._idle_task, self._start_timeout_task, self._commit_timeout_task):
            if task is not None:
                task.cancel()
        self._idle_task = None
        self._start_timeout_task = None
        self._commit_timeout_task = None
        try:
            await self._turns.cancel(reason)
        except Exception:
            logger.debug("cancellation during shutdown failed", exc_info=True)
        self._learner = None
        self._capture = None
        with contextlib.suppress(Exception):
            await self._close_live_stt()
        with contextlib.suppress(Exception):
            await self._turns.drop_tts()
        if not keep_history:
            self.conversations.clear()

    async def _close_live_stt(self) -> None:
        stt, self._live_stt = self._live_stt, None
        for task in (self._stt_task, self._keepalive_task):
            if task is not None and not task.done():
                task.cancel()
        self._stt_task = None
        self._keepalive_task = None
        if stt is not None:
            await stt.close()

    # ------------------------------------------------------------------
    # Small helpers
    # ------------------------------------------------------------------

    def _capture_streaming(self) -> bool:
        return self._capture is not None and self._capture.streaming and self._capture.mode == "live"

    def _touch(self) -> None:
        self._last_activity = time.monotonic()

    async def _set_status(self, state: str, message: str | None = None, capture_id: str | None = None) -> None:
        await self._writer.send_control(
            protocol.event(
                "status", session_id=self.session_id, state=state, message=message, capture_id=capture_id
            ),
            droppable=True,
        )

    async def _send_status(self, state: str, message: str | None = None) -> None:
        await self._writer.send_control(
            protocol.event("status", session_id=self.session_id, state=state, message=message)
        )

    async def _send_session_error(self, code: str, message: str, *, close: bool) -> None:
        await self._writer.send_control(
            protocol.event("session.error", session_id=self.session_id, code=code, message=message)
        )
        log_event("session.error", session_id=self.session_id, code=code, message=message, level=logging.WARNING)
        if close:
            await self._writer.drain()
            await self.request_close()



def speech_speed(value: object) -> float | None:
    """A learner's speaking speed, or None when it is missing or out of range."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not settings.SPEECH_SPEED_MIN <= value <= settings.SPEECH_SPEED_MAX:
        return None
    return float(value)


def _client_message(message: dict) -> dict:
    item = {"role": message["role"], "text": message["content"]}
    if message.get("parts"):
        item["parts"] = message["parts"]
    return item


def _is_uuid(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def _safe_mime_type(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 100:
        return None
    if not re.fullmatch(r"[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+", value.split(";")[0].strip()):
        return None
    return value
