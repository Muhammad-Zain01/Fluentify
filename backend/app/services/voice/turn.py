"""Own response generation, speech delivery, cancellation, and history commits."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import uuid
from collections.abc import Awaitable, Callable, Sequence

from app import settings
from app.contracts import tts as tts_service
from app.contracts.conversation import ConversationHistory
from app.contracts.llm import ToolArgumentsError, ToolCall
from app.contracts.persistence import PersistenceError
from app.contracts.providers import VoiceProviders
from app.contracts.voice import (
    AssistantTextDelta,
    AssistantTextDone,
    AssistantUi,
    AudioEnded,
    AudioPcm,
    AudioStarted,
    ReplyCard,
    ReplyCardDropped,
    ReplyComplete,
    ReplyFailed,
    ReplyText,
    ReplyTools,
    SpeechPhrase,
    TurnCancelled,
    TurnCompleted,
    TurnFailed,
    TurnStarted,
    VoiceEventSink,
    VoiceStatus,
    VoiceTransportError,
)
from app.lib.logger import app_logger
from app.lib.prompts import PromptLoader
from app.services.voice.context import learner_context, review_card, visual_card_instructions
from app.services.voice.conversation import llm_messages
from app.services.voice.reply_stream import ReplyStreamService
from app.services.voice.state import CUT_OFF_MARKER, INTERRUPTED_MARKER, ResponseTurn


class ReplyGenerationError(RuntimeError):
    def __init__(self, stage: str, message: str) -> None:
        super().__init__(message)
        self.stage = stage


class VoiceTurnService:
    def __init__(
        self,
        *,
        session_id: str,
        deps: VoiceProviders,
        sink: VoiceEventSink,
        conversations: ConversationHistory,
        request_close: Callable[[], Awaitable[None]],
        context: Callable[[], Awaitable[list[dict[str, str]]]] | None = None,
        on_reply_saved: Callable[[], None] | None = None,
        lesson_card: Callable[[dict], dict | str] | None = None,
    ) -> None:
        self.session_id = session_id
        self._deps, self._sink = deps, sink
        self._conversations = conversations
        self._request_close = request_close
        # Extra system messages (active vocabulary) loaded fresh for each reply.
        self._context = context
        # Called once each completed reply is in the history.
        self._on_reply_saved = on_reply_saved
        # Adjusts or drops cards during a lesson; checked before the general card rules.
        self._lesson_card = lesson_card
        self.active_turn: ResponseTurn | None = None
        # Set once the client declares it can render visual cards.
        self.ui_cards = False
        # Learner's chosen speaking speed; None keeps the configured default.
        self.speech_speed: float | None = None
        self._reply_stream = ReplyStreamService()
        self._tts: tts_service.StreamingTts | None = None
        self._tts_key: tuple[str | None, str | None] | None = None
        self._tts_events_task: asyncio.Task | None = None
        self._tts_closed_reason: str | None = None
        self._flush_acks: set[int] = set()
        self._ack_event = asyncio.Event()

    async def start(self, input_id: str | None = None) -> None:
        await self.cancel("superseded")
        turn = ResponseTurn(turn_id=str(uuid.uuid4()), input_id=input_id)
        turn.timings.mark("turn_finalized")
        self._flush_acks.clear()
        self._ack_event.clear()
        self.active_turn = turn
        turn.task = asyncio.create_task(self._run_response(turn))

    async def _run_response(self, turn: ResponseTurn) -> None:
        try:
            # One immutable snapshot covers this whole reply, including its prompt and voice.
            snapshot = self._deps.settings_snapshot
            preferences = snapshot() if snapshot is not None else None
            speed = self.speech_speed
            await self._sink.dispatch(TurnStarted(turn.turn_id, turn.input_id))
            await self._sink.dispatch(VoiceStatus("thinking"))
            try:
                tts = await self.ensure_tts(preferences.voice_id if preferences is not None else None)
            except (tts_service.TtsConnectionError, tts_service.TtsConfigError, TimeoutError) as error:
                raise ReplyGenerationError(
                    "tts", "Speech could not be started. Check that the speech service is running."
                ) from error
            # Applied at the reply boundary so one reply never changes speed midway.
            if speed is not None:
                tts.set_speed(speed)
            turn.timings.mark("tts_ready")
            llm = self._deps.create_llm()
            context = await self._context() if self._context is not None else []
            if preferences is not None:
                context = [learner_context(preferences), *context]
            if self.ui_cards:
                context = [*context, {"role": "system", "content": visual_card_instructions()}]
            turn.timings.mark("llm_start")
            history = self._conversations.snapshot()
            async with contextlib.aclosing(
                self._reply_stream.stream_reply(
                    llm,
                    [
                        {"role": "system", "content": PromptLoader("tutor").load()},
                        *context,
                        *llm_messages(history),
                    ],
                    review_card=lambda card: self._review_card(card, history),
                )
            ) as events:
                async for event in events:
                    if turn.cancelled:
                        return
                    if isinstance(event, ReplyText):
                        await self._on_text_delta(turn, event.text)
                    elif isinstance(event, SpeechPhrase):
                        await tts.send_text(event.text)
                        await tts.flush(final=False)
                    elif isinstance(event, ReplyCard):
                        await self._on_card(turn, event.card)
                    elif isinstance(event, ReplyCardDropped):
                        app_logger.event(
                            "reply.card.dropped",
                            session_id=self.session_id,
                            turn_id=turn.turn_id,
                            reason=event.reason,
                            level=logging.WARNING,
                        )
                    elif isinstance(event, ReplyTools):
                        self._validate_tool_calls(event.calls)
                    elif isinstance(event, ReplyComplete):
                        turn.finish_reason, turn.usage = event.finish_reason, event.usage
                        turn.timings.mark("llm_complete")
                    elif isinstance(event, ReplyFailed):
                        raise ReplyGenerationError(f"llm_{event.stage}", event.message)
            if turn.cancelled:
                return
            if not turn.text.strip():
                # A card alone is not a reply: every reply must have spoken text.
                raise ReplyGenerationError("llm", "The tutor returned an empty reply.")
            turn.text_complete = True
            await self._sink.dispatch(AssistantTextDone(turn.turn_id, turn.text, turn.snapshot_parts()))
            try:
                async with asyncio.timeout(settings.VOICE_TTS_FLUSH_TIMEOUT_SECONDS):
                    flush_id = await tts.flush(final=True)
                    turn.timings.mark("tts_flush_sent")
                    if flush_id is not None:
                        await self._wait_flush_ack(flush_id)
            except TimeoutError as error:
                raise ReplyGenerationError("tts", "The speech service did not finish in time.") from error
            if turn.cancelled:
                return
            turn.timings.mark("tts_flush_acked")
            await self._sink.dispatch(AudioEnded(turn.turn_id))
            await self._conversations.commit("assistant", turn.text, parts=turn.snapshot_parts())
            turn.history_committed = True
            if self._on_reply_saved is not None:
                self._on_reply_saved()
            await self._sink.dispatch(TurnCompleted(turn.turn_id, turn.finish_reason))
            app_logger.event(
                "turn.completed",
                session_id=self.session_id,
                turn_id=turn.turn_id,
                finish_reason=turn.finish_reason,
                usage=turn.usage,
                text_chars=len(turn.text),
                cards=[card["type"] for card in turn.cards],
                audio_bytes=turn.audio_bytes,
                timings=turn.timings.summary(),
            )
            await self._ready_status()
        except asyncio.CancelledError:
            raise
        except VoiceTransportError as error:
            await self._abort(turn, str(error))
        except ReplyGenerationError as error:
            await self._fail(turn, stage=error.stage, message=str(error))
        except PersistenceError as error:
            await self._fail(turn, stage="database", message=str(error))
        except (
            tts_service.TtsConnectionError,
            tts_service.TtsConfigError,
            tts_service.TtsClearTimeout,
        ) as error:
            await self._fail(turn, stage="tts", message=str(error))
        except Exception:
            app_logger.exception("voice response failed", session_id=self.session_id, turn_id=turn.turn_id)
            await self._fail(
                turn, stage="internal", message="The reply could not be completed. Please try again."
            )
        finally:
            if self.active_turn is turn:
                self.active_turn = None
            self._sink.forget_turn(turn.turn_id)
            app_logger.content("llm.reply", text=turn.text)

    def _review_card(self, card: dict, history) -> dict | str:
        if self._lesson_card is not None:
            card = self._lesson_card(card)
            if isinstance(card, str):
                return card
        return review_card(card, history)

    async def _on_text_delta(self, turn: ResponseTurn, text: str) -> None:
        if not text:
            return
        if not turn.text_parts:
            turn.timings.mark("llm_first_text")
            app_logger.event(
                "llm.first_text",
                session_id=self.session_id,
                turn_id=turn.turn_id,
                llm_first_text_ms=turn.timings.elapsed_ms("llm_start"),
            )
        part_index = turn.add_text(text)
        sequence = turn.delta_sequence
        turn.delta_sequence += 1
        await self._sink.dispatch(AssistantTextDelta(turn.turn_id, sequence, text, part_index))
        app_logger.content("llm.text.delta", text=text)

    async def _on_card(self, turn: ResponseTurn, card: dict) -> None:
        part_index = turn.add_card(card)
        await self._sink.dispatch(AssistantUi(turn.turn_id, part_index, card))
        app_logger.event(
            "reply.card",
            session_id=self.session_id,
            turn_id=turn.turn_id,
            card_type=card["type"],
            part_index=part_index,
        )

    async def _wait_flush_ack(self, flush_id: int) -> None:
        while flush_id not in self._flush_acks:
            self._ack_event.clear()
            if flush_id in self._flush_acks:
                return
            await self._ack_event.wait()

    def _validate_tool_calls(self, calls: Sequence[ToolCall]) -> None:
        # No tools are registered yet. Validate arguments; never speak them.
        for call in calls:
            try:
                call.arguments()
            except ToolArgumentsError as error:
                app_logger.event(
                    "llm.tool_call.invalid",
                    session_id=self.session_id,
                    name=call.name,
                    error=str(error),
                    level=logging.WARNING,
                )
        app_logger.event(
            "llm.tool_calls.ignored",
            session_id=self.session_id,
            count=len(calls),
            names=[call.name for call in calls],
            level=logging.WARNING,
        )

    async def _fail(self, turn: ResponseTurn, *, stage: str, message: str) -> None:
        if turn.cancelled:
            return
        turn.cancelled = True
        turn.error_stage, turn.error_message = stage, message
        self._sink.cancel_turn(turn.turn_id)
        await self._clear_tts()
        await self._sink.dispatch(TurnFailed(turn.turn_id, stage, message))
        if turn.text_parts and not turn.history_committed:
            try:
                await self._conversations.commit(
                    "assistant", CUT_OFF_MARKER, persisted_content=turn.text, parts=turn.snapshot_parts()
                )
                turn.history_committed = True
            except PersistenceError:
                await self._request_close()
        app_logger.event(
            "turn.failed",
            session_id=self.session_id,
            turn_id=turn.turn_id,
            stage=stage,
            message=message,
            partial=bool(turn.text_parts),
            text_chars=len(turn.text),
            timings=turn.timings.summary(),
            level=logging.WARNING,
        )
        await self._ready_status()

    async def _abort(self, turn: ResponseTurn, message: str) -> None:
        await self._fail(turn, stage="network", message=message)
        await self._request_close()

    async def cancel(self, reason: str) -> ResponseTurn | None:
        turn = self.active_turn
        if turn is None:
            return None
        turn.cancelled = True
        self._sink.cancel_turn(turn.turn_id)
        if turn.task is not None and turn.task is not asyncio.current_task() and not turn.task.done():
            turn.task.cancel()
            done, _ = await asyncio.wait({turn.task}, timeout=5)
            if done:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    turn.task.result()
            else:
                turn.task.add_done_callback(self._consume_task_result)
        await self._clear_tts()
        if turn.error_message is not None:
            await self._sink.dispatch(
                TurnFailed(turn.turn_id, turn.error_stage or "internal", turn.error_message)
            )
        else:
            await self._sink.dispatch(TurnCancelled(turn.turn_id, reason))
            if turn.text_parts and not turn.history_committed:
                await self._conversations.commit(
                    "assistant",
                    turn.text if turn.text_complete else INTERRUPTED_MARKER,
                    persisted_content=turn.text,
                    parts=turn.snapshot_parts(),
                )
                turn.history_committed = True
                if self._on_reply_saved is not None:
                    self._on_reply_saved()
        app_logger.event(
            "turn.cancelled",
            session_id=self.session_id,
            turn_id=turn.turn_id,
            reason=reason,
            text_chars=len(turn.text),
            audio_bytes=turn.audio_bytes,
            timings=turn.timings.summary(),
        )
        if self.active_turn is turn:
            self.active_turn = None
        await self._ready_status()
        return turn

    async def _clear_tts(self) -> None:
        if self._tts is None or self._tts_closed_reason is not None:
            return
        try:
            await self._tts.clear(settings.VOICE_TTS_CLEAR_TIMEOUT_SECONDS)
        except Exception as error:
            app_logger.event(
                "tts.clear.failed", session_id=self.session_id, error=str(error), level=logging.WARNING
            )
            await self.drop_tts()

    async def ensure_tts(self, voice: str | None = None) -> tts_service.StreamingTts:
        if voice is None:
            snapshot = self._deps.settings_snapshot
            if snapshot is not None:
                voice = snapshot().voice_id
        identity = self._deps.speech_identity
        key = (identity() if identity is not None else None, voice)
        if self._tts is not None and self._tts_closed_reason is None and key == self._tts_key:
            return self._tts
        await self.drop_tts()
        factory = self._deps.create_tts_for_voice
        tts = (
            factory(voice) if voice is not None and factory is not None else self._deps.create_streaming_tts()
        )
        started = time.monotonic()
        try:
            async with asyncio.timeout(settings.VOICE_TTS_READY_TIMEOUT_SECONDS):
                await tts.connect()
        except BaseException:
            await tts.close()
            raise
        self._tts = tts
        self._tts_key = key
        self._tts_closed_reason = None
        self._flush_acks.clear()
        self._ack_event.clear()
        self._tts_events_task = asyncio.create_task(self._tts_events_loop(tts))
        app_logger.event(
            "tts.connection.acquired",
            session_id=self.session_id,
            connect_ms=round((time.monotonic() - started) * 1000, 2),
            sample_rate=tts.sample_rate,
        )
        return tts

    async def drop_tts(self) -> None:
        tts, self._tts = self._tts, None
        self._tts_key = None
        task, self._tts_events_task = self._tts_events_task, None
        if task is not None and task is not asyncio.current_task():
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
                    await self._on_audio(tts, event.pcm)
                elif isinstance(event, tts_service.TtsFlushed):
                    self._flush_acks.add(event.flush_id)
                    self._ack_event.set()
                elif isinstance(event, (tts_service.TtsError, tts_service.TtsClosed)):
                    message = (
                        event.message
                        if isinstance(event, tts_service.TtsError)
                        else "The speech connection closed before the reply finished."
                    )
                    if isinstance(event, tts_service.TtsClosed):
                        self._tts_closed_reason = event.reason
                    turn = self.active_turn
                    if turn is not None:
                        await self._fail(turn, stage="tts", message=message)
                        if turn.task is not None:
                            turn.task.cancel()
                    if isinstance(event, tts_service.TtsClosed) or self._tts is not tts:
                        return
        except asyncio.CancelledError:
            return
        except VoiceTransportError as error:
            turn = self.active_turn
            if turn is not None:
                await self._abort(turn, str(error))
        except Exception:
            app_logger.exception("tts.events.failed", session_id=self.session_id)
            turn = self.active_turn
            if turn is not None:
                await self._fail(turn, stage="tts", message="Speech delivery failed. Please try again.")
                if turn.task is not None:
                    turn.task.cancel()

    async def _on_audio(self, tts: tts_service.StreamingTts, pcm: bytes) -> None:
        turn = self.active_turn
        if turn is None or turn.cancelled or not pcm:
            return
        if not turn.audio_started:
            turn.audio_started = True
            turn.timings.mark("tts_first_pcm")
            await self._sink.dispatch(AudioStarted(turn.turn_id, tts.sample_rate))
            await self._sink.dispatch(VoiceStatus("speaking"))
        turn.audio_bytes += len(pcm)
        await self._sink.dispatch(
            AudioPcm(turn.turn_id, turn.audio_sequence, turn.audio_samples, pcm, tts.sample_rate)
        )
        turn.audio_sequence += 1
        turn.audio_samples += len(pcm) // 2
        turn.timings.mark("audio_enqueued")

    async def _ready_status(self) -> None:
        await self._sink.dispatch(VoiceStatus("ready"))

    @staticmethod
    def _consume_task_result(task: asyncio.Task) -> None:
        with contextlib.suppress(asyncio.CancelledError, Exception):
            task.result()
