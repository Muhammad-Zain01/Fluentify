"""Voice session orchestration.

One ``VoiceSession`` owns the conversation for one WebSocket connection:

* a continuously running receive path (driven by the API layer),
* a single writer task so concurrent producers cannot interleave,
* a live-STT task and a learner-turn assembler,
* at most one active response task per session,
* concurrent LLM -> TTS sending and TTS audio receiving,
* cancellation that stops generation, clears provider buffers, and drops
  late output of the cancelled turn,
* history commit rules (a reply is committed once it completed; interrupted
  replies leave a concise marker instead of unheard content).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
import uuid
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from app import protocol, settings
from app.observability import TurnTimings, log_content, log_event
from app.protocol import ProtocolError
from app.services import providers
from app.services import stt as stt_service
from app.services import tts as tts_service
from app.services.llm import (
    Completed,
    StreamError,
    TextDelta,
    ToolArgumentsError,
    ToolCallAssembler,
    ToolCallDelta,
)

logger = logging.getLogger("english_tutor.voice")

CONTROL_SEND_TIMEOUT_SECONDS = 5.0
WRITER_SEND_TIMEOUT_SECONDS = 15.0
INTERRUPTED_MARKER = "[The tutor's reply was interrupted by the learner.]"
CUT_OFF_MARKER = "[The tutor's reply was cut off before it finished.]"
_MIN_EARLY_FLUSH_CHARS = 16
_BOUNDARY_RE = re.compile(r"[.!?…][\"')\]]*\s*$")


class BackpressureError(RuntimeError):
    """The client is not consuming audio fast enough."""


class SocketWriter:
    """One ordered queue: audio.end may never overtake its PCM frames."""

    def __init__(self, websocket, *, control_queue_size=256, audio_queue_size=256,
                 send_timeout=WRITER_SEND_TIMEOUT_SECONDS):
        self._websocket = websocket
        self._queue = asyncio.Queue(maxsize=control_queue_size + audio_queue_size)
        self._cancelled_turns = set()
        self._send_timeout = send_timeout
        self._closing = False
        self.closed = False
        self.failure = None
        self.on_failure = None
        self._task = asyncio.create_task(self._run())

    async def send_control(self, payload, *, droppable=False):
        if self.closed or self._closing:
            return
        try:
            self._queue.put_nowait(("control", payload))
        except asyncio.QueueFull:
            if droppable:
                return
            await asyncio.wait_for(
                self._queue.put(("control", payload)), CONTROL_SEND_TIMEOUT_SECONDS
            )

    async def send_audio(self, turn_id, frame):
        if self.closed or self._closing or turn_id in self._cancelled_turns:
            return
        try:
            self._queue.put_nowait(("audio", (turn_id, frame)))
        except asyncio.QueueFull as error:
            raise BackpressureError("The connection cannot keep up with the audio stream.") from error

    def cancel_turn(self, turn_id):
        self._cancelled_turns.add(turn_id)

    async def drain(self):
        if not self.closed:
            await asyncio.wait_for(self._queue.join(), self._send_timeout)

    async def close(self, timeout=3.0):
        self._closing = True
        if not self._task.done():
            try:
                await asyncio.wait_for(self._queue.put(None), timeout)
                await asyncio.wait_for(asyncio.shield(self._task), timeout)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await self._task
        self.closed = True

    async def _run(self):
        try:
            while True:
                item = await self._queue.get()
                try:
                    if item is None:
                        return
                    kind, value = item
                    if kind == "audio":
                        turn_id, frame = value
                        if turn_id not in self._cancelled_turns:
                            await asyncio.wait_for(self._websocket.send_bytes(frame), self._send_timeout)
                    else:
                        turn_id = value.get("turn_id")
                        if (turn_id in self._cancelled_turns and value.get("type") in
                            ("assistant.text.delta", "assistant.text.done", "audio.start", "audio.end", "turn.completed")):
                            continue
                        await asyncio.wait_for(self._websocket.send_json(value), self._send_timeout)
                finally:
                    self._queue.task_done()
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self.failure = str(error) or error.__class__.__name__
            log_event("socket.writer.failed", error=self.failure, level=logging.WARNING)
            if self.on_failure is not None:
                self.on_failure(self.failure)
        finally:
            self.closed = True


@dataclass
class CaptureState:
    capture_id: str
    mode: str  # "live" | "batch"
    mime_type: str | None = None
    sample_rate: int = settings.VOICE_INPUT_SAMPLE_RATE
    streaming: bool = False
    last_sequence: int = -1
    last_sample_offset: int = 0
    last_frame_at: float = 0.0


@dataclass
class LearnerTurn:
    turn_id: str
    capture_id: str | None
    finalized: list[str] = field(default_factory=list)
    interim: str = ""
    started_at: float = 0.0
    commit_requested: bool = False
    finalizing: bool = False

    @property
    def draft(self) -> str:
        parts = [*self.finalized]
        if self.interim:
            parts.append(self.interim)
        return " ".join(part for part in parts if part).strip()


@dataclass
class ResponseTurn:
    turn_id: str
    input_id: str | None = None
    task: asyncio.Task | None = None
    text_parts: list[str] = field(default_factory=list)
    cancelled: bool = False
    error_stage: str | None = None
    error_message: str | None = None
    finish_reason: str | None = None
    usage: dict | None = None
    delta_sequence: int = 0
    audio_sequence: int = 0
    audio_samples: int = 0
    audio_bytes: int = 0
    audio_started: bool = False
    pending_optional_flush: int | None = None
    flush_window_started_at: float | None = None
    buffered_chars: int = 0
    timings: TurnTimings = field(default_factory=TurnTimings)

    @property
    def text(self) -> str:
        return "".join(self.text_parts)


class VoiceSession:
    def __init__(
        self,
        *,
        session_id: str,
        writer: SocketWriter,
        deps: providers.VoiceDeps,
        close_socket: Callable[[], Awaitable[None]],
        resume_token: str | None = None,
        history: list[dict[str, str]] | None = None,
        registry: SessionRegistry | None = None,
    ) -> None:
        self.session_id = session_id
        self.resume_token = resume_token or protocol.new_id()
        self.history: list[dict[str, str]] = list(history or [])
        self._registry = registry or SESSIONS
        self.started = False
        self.closed = False
        self.started_event = asyncio.Event()

        self._writer = writer
        self._deps = deps
        self._close_socket = close_socket
        self._generation = 0
        self._input_sample_rate = settings.VOICE_INPUT_SAMPLE_RATE
        self._capture: CaptureState | None = None
        self._input_generation = 0
        self._pending_batch = None
        self._batch_task: asyncio.Task | None = None
        self._learner: LearnerTurn | None = None
        self._active_turn: ResponseTurn | None = None
        self._live_stt: stt_service.LiveStt | None = None
        self._stt_task: asyncio.Task | None = None
        self._keepalive_task: asyncio.Task | None = None
        self._commit_timeout_task: asyncio.Task | None = None
        self._tts: tts_service.StreamingTts | None = None
        self._tts_events_task: asyncio.Task | None = None
        self._tts_closed_reason: str | None = None
        self._tts_flush_acks: set[int] = set()
        self._tts_ack_event = asyncio.Event()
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
            await self._cancel_active_turn("learner_speaking")
        elif kind == "session.ping":
            self._touch()
        elif kind in ("playback.started", "playback.progress", "playback.ended"):
            await self._handle_playback(payload)
        elif kind == "session.reset":
            await self._handle_reset()
        elif kind == "session.stop":
            await self._handle_stop()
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
            restored_history = self._registry.claim_resume(resume_token)
            if restored_history is not None:
                self.history = restored_history
                restored = True
        input_config = payload.get("input") if isinstance(payload.get("input"), dict) else {}
        encoding = input_config.get("encoding") or "pcm_s16le"
        sample_rate = input_config.get("sample_rate")
        if encoding == "pcm_s16le" and sample_rate in settings.SUPPORTED_INPUT_SAMPLE_RATES:
            self._input_sample_rate = int(sample_rate)
        else:
            self._input_sample_rate = settings.VOICE_INPUT_SAMPLE_RATE
        try:
            tts = await self._ensure_tts()
        except Exception as error:
            await self._send_session_error("tts", str(error), close=True)
            return
        self.started = True
        self.started_event.set()
        if self._start_timeout_task is not None:
            self._start_timeout_task.cancel()
            self._start_timeout_task = None
        await self._writer.send_control(
            protocol.event(
                "session.ready",
                session_id=self.session_id,
                resume_token=self.resume_token,
                input={"encoding": "pcm_s16le", "sample_rate": self._input_sample_rate},
                output={"encoding": "pcm_s16le", "sample_rate": tts.sample_rate, "channels": 1},
                capabilities={
                    "live_stt": bool(self._deps.live_stt_available()),
                    "batch_stt": bool(self._deps.batch_stt_available()),
                },
                restored=restored,
                history=(
                    [{"role": m["role"], "text": m["content"]} for m in self.history]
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
            except (stt_service.SttConfigError, stt_service.SttConnectionError, providers.ProviderConfigError) as error:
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
            batch = self._deps.create_batch_stt()
            result = await asyncio.to_thread(
                batch.transcribe, payload, content_type=capture.mime_type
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
        self._commit_user(text)
        await self._start_response(input_id=capture.capture_id)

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
        self._commit_user(text)
        await self._start_response()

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

    # ------------------------------------------------------------------
    # Response turns
    # ------------------------------------------------------------------

    async def _start_response(self, input_id: str | None = None) -> None:
        if self._active_turn is not None:
            await self._cancel_active_turn("superseded")
        turn = ResponseTurn(turn_id=protocol.new_id(), input_id=input_id)
        turn.timings.mark("turn_finalized")
        self._tts_flush_acks.clear()
        self._tts_ack_event.clear()
        self._active_turn = turn
        turn.task = asyncio.create_task(self._run_response(turn))

    async def _run_response(self, turn: ResponseTurn) -> None:
        try:
            await self._writer.send_control(
                protocol.event("turn.started", session_id=self.session_id,
                               turn_id=turn.turn_id, input_id=turn.input_id)
            )
            await self._set_status("thinking")
            try:
                tts = await self._ensure_tts()
            except Exception as error:
                await self._fail_turn(turn, stage="tts", message=str(error), keep_partial=False)
                return
            turn.timings.mark("tts_ready")
            llm = self._deps.create_llm()
            assembler = ToolCallAssembler()
            stream_error: StreamError | None = None
            turn.timings.mark("llm_start")
            async with contextlib.aclosing(llm.stream_chat(list(self.history))) as events:
                async for event in events:
                    if turn.cancelled:
                        return
                    if isinstance(event, TextDelta):
                        await self._on_text_delta(turn, tts, event.text)
                    elif isinstance(event, ToolCallDelta):
                        assembler.add(event)
                    elif isinstance(event, Completed):
                        turn.finish_reason = event.finish_reason
                        turn.usage = event.usage
                        turn.timings.mark("llm_complete")
                    elif isinstance(event, StreamError):
                        stream_error = event
                        break
            if turn.cancelled:
                return
            if stream_error is not None:
                await self._fail_turn(
                    turn,
                    stage=f"llm_{stream_error.stage}",
                    message=stream_error.message,
                    keep_partial=bool(turn.text_parts),
                )
                return
            if not turn.text_parts:
                await self._fail_turn(
                    turn, stage="llm", message="The tutor returned an empty reply.", keep_partial=False
                )
                return
            await self._handle_tool_calls(assembler.calls())
            await self._writer.send_control(
                protocol.event(
                    "assistant.text.done",
                    session_id=self.session_id,
                    turn_id=turn.turn_id,
                    text=turn.text,
                )
            )
            flush_id = await tts.flush(final=True)
            turn.timings.mark("tts_flush_sent")
            if flush_id is not None and not await self._wait_flush_ack(
                flush_id, settings.VOICE_TTS_FLUSH_TIMEOUT_SECONDS
            ):
                log_event(
                    "tts.flush.ack_timeout",
                    session_id=self.session_id,
                    turn_id=turn.turn_id,
                    flush_id=flush_id,
                    level=logging.WARNING,
                )
                await self._fail_turn(turn, stage="tts", message="The speech service did not finish in time.", keep_partial=True)
                await self._drop_tts()
                return
            turn.timings.mark("tts_flush_acked")
            await self._writer.send_control(
                protocol.event("audio.end", session_id=self.session_id, turn_id=turn.turn_id)
            )
            self._commit_assistant(turn.text)
            await self._writer.send_control(
                protocol.event(
                    "turn.completed",
                    session_id=self.session_id,
                    turn_id=turn.turn_id,
                    finish_reason=turn.finish_reason,
                )
            )
            log_event(
                "turn.completed",
                session_id=self.session_id,
                turn_id=turn.turn_id,
                finish_reason=turn.finish_reason,
                usage=turn.usage,
                text_chars=len(turn.text),
                audio_bytes=turn.audio_bytes,
                timings=turn.timings.summary(),
            )
            if self._capture_streaming():
                await self._set_status("listening")
            else:
                await self._set_status("ready")
        except asyncio.CancelledError:
            raise
        except (
            tts_service.TtsConnectionError,
            tts_service.TtsConfigError,
            tts_service.TtsFlushRejected,
            tts_service.TtsFlushTimeout,
            tts_service.TtsClearTimeout,
            providers.ProviderConfigError,
            stt_service.SttConfigError,
        ) as error:
            if not turn.cancelled:
                await self._fail_turn(turn, stage="tts", message=str(error), keep_partial=bool(turn.text_parts))
                await self._drop_tts()
        except BackpressureError as error:
            await self._abort_turn_and_session(turn, stage="network", message=str(error))
        except Exception:
            logger.exception("voice response failed")
            if not turn.cancelled:
                await self._fail_turn(
                    turn,
                    stage="internal",
                    message="The reply could not be completed. Please try again.",
                    keep_partial=bool(turn.text_parts),
                )
        finally:
            if self._active_turn is turn:
                self._active_turn = None
            log_content("llm.reply", text=turn.text)

    async def _on_text_delta(self, turn: ResponseTurn, tts: tts_service.StreamingTts, text: str) -> None:
        if not text:
            return
        if not turn.text_parts:
            turn.timings.mark("llm_first_text")
        turn.text_parts.append(text)
        sequence = turn.delta_sequence
        turn.delta_sequence += 1
        await self._writer.send_control(
            protocol.event(
                "assistant.text.delta",
                session_id=self.session_id,
                turn_id=turn.turn_id,
                seq=sequence,
                text=text,
            )
        )
        log_content("llm.text.delta", text=text)
        await tts.send_text(text)
        await self._maybe_early_flush(turn, tts, text)

    async def _maybe_early_flush(
        self, turn: ResponseTurn, tts: tts_service.StreamingTts, text: str
    ) -> None:
        if turn.audio_started or turn.pending_optional_flush is not None:
            return
        now = time.monotonic()
        if turn.flush_window_started_at is None:
            turn.flush_window_started_at = now
            turn.buffered_chars = 0
        turn.buffered_chars += len(text)
        if turn.buffered_chars < _MIN_EARLY_FLUSH_CHARS:
            return
        boundary = bool(_BOUNDARY_RE.search(text))
        waited = (now - turn.flush_window_started_at) * 1000 >= settings.VOICE_TTS_FIRST_FLUSH_WAIT_MS
        if not boundary and not waited:
            return
        flush_id = await tts.flush(final=False)
        if flush_id is None:
            turn.flush_window_started_at = now
            turn.buffered_chars = 0
            return
        turn.pending_optional_flush = flush_id
        turn.flush_window_started_at = None
        turn.buffered_chars = 0

    async def _wait_flush_ack(self, flush_id: int, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while flush_id not in self._tts_flush_acks:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            self._tts_ack_event.clear()
            if flush_id in self._tts_flush_acks:
                return True
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._tts_ack_event.wait(), remaining)
        return True

    async def _handle_tool_calls(self, calls: list) -> bool:
        """Orchestration seam for future tools.

        A complete implementation assembles arguments, validates them, runs
        registered tools, appends results to history, and resumes LLM
        streaming for a bounded number of iterations. No tools are registered
        yet, so calls are validated and dropped: they must never reach TTS.
        """
        if not calls:
            return False
        for call in calls:
            try:
                call.arguments()
            except ToolArgumentsError as error:
                log_event(
                    "llm.tool_call.invalid",
                    session_id=self.session_id,
                    name=call.name,
                    error=str(error),
                    level=logging.WARNING,
                )
        log_event(
            "llm.tool_calls.ignored",
            session_id=self.session_id,
            count=len(calls),
            names=[call.name for call in calls],
            level=logging.WARNING,
        )
        return False

    async def _fail_turn(
        self, turn: ResponseTurn, *, stage: str, message: str, keep_partial: bool
    ) -> None:
        if turn.cancelled:
            return
        turn.cancelled = True
        turn.error_stage = stage
        turn.error_message = message
        self._writer.cancel_turn(turn.turn_id)
        # An LLM failure can leave a speech request in flight too. Clear it
        # before allowing the next turn to own this provider's audio stream.
        await self._clear_tts_after_cancel()
        await self._writer.send_control(
            protocol.event(
                "turn.error",
                session_id=self.session_id,
                turn_id=turn.turn_id,
                stage=stage,
                message=message,
            )
        )
        if keep_partial and turn.text_parts:
            self._commit_marker(CUT_OFF_MARKER)
        log_event(
            "turn.failed",
            session_id=self.session_id,
            turn_id=turn.turn_id,
            stage=stage,
            message=message,
            partial=keep_partial,
            text_chars=len(turn.text),
            timings=turn.timings.summary(),
            level=logging.WARNING,
        )
        if self._capture_streaming():
            await self._set_status("listening")
        else:
            await self._set_status("ready")

    async def _abort_turn_and_session(self, turn: ResponseTurn, *, stage: str, message: str) -> None:
        await self._fail_turn(turn, stage=stage, message=message, keep_partial=bool(turn.text_parts))
        log_event("session.aborted", session_id=self.session_id, reason=message, level=logging.WARNING)
        await self.request_close()

    # ------------------------------------------------------------------
    # Cancellation
    # ------------------------------------------------------------------

    async def _handle_turn_cancel(self, payload: dict) -> None:
        turn = self._active_turn
        if turn is None or (payload.get("turn_id") and payload["turn_id"] != turn.turn_id):
            log_event("turn.cancel.unmatched", session_id=self.session_id)
            return
        await self._cancel_active_turn("client_request")

    async def _cancel_active_turn(self, reason: str) -> ResponseTurn | None:
        turn = self._active_turn
        if turn is None:
            return None
        turn.cancelled = True
        self._writer.cancel_turn(turn.turn_id)
        if turn.task is not None and not turn.task.done():
            turn.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, asyncio.TimeoutError, Exception):
                await asyncio.wait_for(asyncio.shield(turn.task), timeout=5)
        await self._clear_tts_after_cancel()
        if turn.error_message is not None:
            await self._writer.send_control(
                protocol.event(
                    "turn.error",
                    session_id=self.session_id,
                    turn_id=turn.turn_id,
                    stage=turn.error_stage or "internal",
                    message=turn.error_message,
                )
            )
        else:
            await self._writer.send_control(
                protocol.event(
                    "turn.cancelled",
                    session_id=self.session_id,
                    turn_id=turn.turn_id,
                    reason=reason,
                )
            )
        if turn.text_parts and turn.error_message is None:
            self._commit_marker(INTERRUPTED_MARKER)
        log_event(
            "turn.cancelled",
            session_id=self.session_id,
            turn_id=turn.turn_id,
            reason=reason,
            text_chars=len(turn.text),
            audio_bytes=turn.audio_bytes,
            timings=turn.timings.summary(),
        )
        if self._active_turn is turn:
            self._active_turn = None
        if self._capture_streaming():
            await self._set_status("listening")
        else:
            await self._set_status("ready")
        return turn

    async def _clear_tts_after_cancel(self) -> None:
        tts = self._tts
        if tts is None or self._tts_closed_reason is not None:
            return
        try:
            await tts.clear(settings.VOICE_TTS_CLEAR_TIMEOUT_SECONDS)
        except Exception as error:
            log_event(
                "tts.clear.failed",
                session_id=self.session_id,
                error=str(error),
                level=logging.WARNING,
            )
            await self._drop_tts()

    # ------------------------------------------------------------------
    # TTS plumbing
    # ------------------------------------------------------------------

    async def _ensure_tts(self) -> tts_service.StreamingTts:
        if self._tts is not None and self._tts_closed_reason is None:
            return self._tts
        if self._tts is not None:
            await self._drop_tts()
        tts = self._deps.create_streaming_tts()
        started = time.monotonic()
        await tts.connect()
        self._tts = tts
        self._tts_closed_reason = None
        self._tts_flush_acks.clear()
        self._tts_ack_event.clear()
        self._tts_events_task = asyncio.create_task(self._tts_events_loop(tts))
        log_event(
            "tts.connection.acquired",
            session_id=self.session_id,
            cold=True,
            connect_ms=round((time.monotonic() - started) * 1000, 2),
            sample_rate=tts.sample_rate,
        )
        return tts

    async def _drop_tts(self) -> None:
        tts, self._tts = self._tts, None
        task, self._tts_events_task = self._tts_events_task, None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        if tts is not None:
            with contextlib.suppress(Exception):
                await tts.close()
        self._tts_closed_reason = None

    async def _tts_events_loop(self, tts: tts_service.StreamingTts) -> None:
        try:
            async for event in tts.events():
                if isinstance(event, tts_service.TtsAudio):
                    await self._on_tts_audio(tts, event.pcm)
                elif isinstance(event, tts_service.TtsFlushed):
                    self._tts_flush_acks.add(event.flush_id)
                    turn = self._active_turn
                    if turn is not None and turn.pending_optional_flush == event.flush_id:
                        turn.pending_optional_flush = None
                    self._tts_ack_event.set()
                elif isinstance(event, tts_service.TtsWarning):
                    log_event(
                        "tts.provider_warning",
                        session_id=self.session_id,
                        description=event.description,
                        level=logging.WARNING,
                    )
                elif isinstance(event, tts_service.TtsError):
                    turn = self._active_turn
                    if turn is not None and not turn.cancelled:
                        await self._fail_turn(turn, stage="tts", message=event.message, keep_partial=True)
                        if turn.task is not None:
                            turn.task.cancel()
                    log_event(
                        "tts.provider_error",
                        session_id=self.session_id,
                        message=event.message,
                        level=logging.WARNING,
                    )
                elif isinstance(event, tts_service.TtsClosed):
                    self._tts_closed_reason = event.reason
                    turn = self._active_turn
                    if turn is not None and not turn.cancelled:
                        await self._fail_turn(turn, stage="tts", message="The speech connection closed before the reply finished.", keep_partial=True)
                        if turn.task is not None:
                            turn.task.cancel()
                    log_event(
                        "tts.connection.lost",
                        session_id=self.session_id,
                        reason=event.reason,
                        level=logging.WARNING,
                    )
                    return
        except asyncio.CancelledError:
            return
        except Exception as error:
            log_event("tts.events.failed", session_id=self.session_id, error=str(error), level=logging.WARNING)

    async def _on_tts_audio(self, tts: tts_service.StreamingTts, pcm: bytes) -> None:
        turn = self._active_turn
        if turn is None or turn.cancelled or not pcm:
            return
        if not turn.audio_started:
            turn.audio_started = True
            turn.timings.mark("tts_first_pcm")
            await self._writer.send_control(
                protocol.event(
                    "audio.start",
                    session_id=self.session_id,
                    turn_id=turn.turn_id,
                    encoding="pcm_s16le",
                    sample_rate=tts.sample_rate,
                    channels=1,
                )
            )
            await self._set_status("speaking")
        turn.audio_bytes += len(pcm)
        frame = protocol.encode_audio_frame(
            kind=protocol.KIND_OUTPUT_AUDIO,
            stream_id=turn.turn_id,
            sequence=turn.audio_sequence,
            sample_offset=turn.audio_samples,
            payload=pcm,
        )
        turn.audio_sequence += 1
        turn.audio_samples += len(pcm) // 2
        try:
            await self._writer.send_audio(turn.turn_id, frame)
        except BackpressureError as error:
            await self._abort_turn_and_session(turn, stage="network", message=str(error))

    # ------------------------------------------------------------------
    # History and text input
    # ------------------------------------------------------------------

    def _commit_user(self, text: str) -> None:
        self.history.append({"role": "user", "content": text})
        self._trim_history()

    def _commit_assistant(self, text: str) -> None:
        self.history.append({"role": "assistant", "content": text})
        self._trim_history()

    def _commit_marker(self, marker: str) -> None:
        self.history.append({"role": "assistant", "content": marker})
        self._trim_history()

    def _trim_history(self) -> None:
        if len(self.history) > settings.LLM_MAX_HISTORY:
            del self.history[: len(self.history) - settings.LLM_MAX_HISTORY]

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
        self._commit_user(value)
        await self._start_response(input_id=payload.get("request_id"))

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

    async def _handle_reset(self) -> None:
        self._registry.discard_resume(self.resume_token)
        self._generation += 1
        self._invalidate_batch()
        await self._cancel_active_turn("reset")
        self._learner = None
        self._capture = None
        self._ignore_from_finalize = False
        await self._close_live_stt()
        await self._drop_tts()
        self.history.clear()
        self.resume_token = protocol.new_id()
        self._tts_flush_acks.clear()
        self._tts_ack_event.clear()
        await self._set_status("ready")
        log_event("session.reset", session_id=self.session_id)

    async def _handle_stop(self) -> None:
        log_event("session.stopped", session_id=self.session_id)
        await self._shutdown(reason="session_stop", keep_history=False)
        self.closed = True
        self._registry.discard_resume(self.resume_token)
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
                if self._active_turn is not None or self._capture is not None or self._batch_task is not None:
                    continue
                if time.monotonic() - self._last_activity < settings.VOICE_SESSION_IDLE_TIMEOUT_SECONDS:
                    continue
                log_event("session.idle_timeout", session_id=self.session_id)
                await self._set_status(
                    "ready", message="Session closed after inactivity. Reconnect to continue."
                )
                await self.request_close()
                return
        except asyncio.CancelledError:
            return

    async def request_close(self) -> None:
        self.closed = True
        with contextlib.suppress(Exception):
            await self._close_socket()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def on_disconnect(self) -> None:
        self.closed = True
        await self._shutdown(reason="disconnect", keep_history=True)
        if self.history:
            self._registry.store_resume(self.resume_token, self.history)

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
            await self._cancel_active_turn(reason)
        except Exception:
            logger.debug("cancellation during shutdown failed", exc_info=True)
        self._learner = None
        self._capture = None
        with contextlib.suppress(Exception):
            await self._close_live_stt()
        with contextlib.suppress(Exception):
            await self._drop_tts()
        if not keep_history:
            self.history.clear()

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


class SessionRegistry:
    """Bounded, expiring store for resume tokens and live sessions."""

    def __init__(self, *, resume_limit: int = 64) -> None:
        self._sessions: OrderedDict[str, VoiceSession] = OrderedDict()
        self._resumable: OrderedDict[str, tuple[list[dict[str, str]], float]] = OrderedDict()
        self._resume_limit = resume_limit

    def register(self, session: VoiceSession) -> None:
        self._prune()
        self._sessions[session.session_id] = session
        while len(self._sessions) > settings.VOICE_MAX_SESSIONS:
            _, oldest = self._sessions.popitem(last=False)
            if not oldest.closed:
                log_event(
                    "session.evicted",
                    session_id=oldest.session_id,
                    level=logging.WARNING,
                )
                asyncio.get_running_loop().create_task(oldest.request_close())

    def store_resume(self, token: str, history: list[dict[str, str]]) -> None:
        self._prune()
        self._resumable[token] = (
            [dict(message) for message in history],
            time.monotonic() + settings.VOICE_SESSION_IDLE_TIMEOUT_SECONDS,
        )
        while len(self._resumable) > self._resume_limit:
            self._resumable.popitem(last=False)

    def claim_resume(self, token: str) -> list[dict[str, str]] | None:
        self._prune()
        entry = self._resumable.pop(token, None)
        if entry is None:
            return None
        history, expires_at = entry
        if time.monotonic() > expires_at:
            return None
        return history

    def discard_resume(self, token: str) -> None:
        self._resumable.pop(token, None)

    def drop_session(self, session: VoiceSession) -> None:
        self._sessions.pop(session.session_id, None)

    def forget(self, session: VoiceSession) -> None:
        self._sessions.pop(session.session_id, None)
        self.discard_resume(session.resume_token)

    def _prune(self) -> None:
        now = time.monotonic()
        for token, (_, expires_at) in list(self._resumable.items()):
            if now > expires_at:
                self._resumable.pop(token, None)
        for session_id, session in list(self._sessions.items()):
            if session.closed:
                self._sessions.pop(session_id, None)


SESSIONS = SessionRegistry()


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
