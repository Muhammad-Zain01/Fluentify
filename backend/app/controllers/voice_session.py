"""Route WebSocket commands and manage capture, input, and session lifecycle.

VoiceTurnService owns reply generation, speech coordination, cancellation, and
history commit rules. VoiceEventDispatcher maps its domain events to the wire.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from app import settings
from app.contracts.conversation import SessionRecord
from app.contracts.lessons import LessonStorageError
from app.contracts.memory import MemoryStorageError
from app.contracts.persistence import DurationError, PersistenceError
from app.contracts.providers import VoiceProviders
from app.contracts.voice import RegisteredSession
from app.controllers.voice_event_dispatcher import VoiceEventDispatcher
from app.domain.lessons import relevant_mistakes
from app.domain.sessions import InvalidDuration, validate_duration
from app.domain.settings import SPEECH_SPEED_MAX, SPEECH_SPEED_MIN
from app.lib import protocol
from app.lib.logger import app_logger
from app.lib.protocol import ProtocolError
from app.lib.socket_writer import SocketWriter
from app.repositories.lessons import LessonRepository
from app.repositories.memory import MemoryRepository
from app.repositories.sessions import SessionRepository
from app.repositories.vocabulary import VocabularyRepository
from app.schemas.voice_commands import CaptureStartCommand, decode_command, speech_speed
from app.services.lessons.assessor import LessonAssessor
from app.services.lessons.catalog import LessonCatalog
from app.services.lessons.runner import LessonRunner
from app.services.memory_context import MemoryContext
from app.services.memory_embeddings import MemoryEmbeddings
from app.services.performance_evaluator import PerformanceEvaluator
from app.services.performance_tracker import PerformanceTracker
from app.services.session_titles import AutoTitler, SessionTitleWriter
from app.services.vocabulary.context import ActiveVocabularyContext
from app.services.vocabulary.embeddings import VocabularyEmbeddings
from app.services.vocabulary.suggestions import VocabularySuggester
from app.services.voice.capture import CaptureService
from app.services.voice.conversation import ConversationBuffer
from app.services.voice.registry import SessionRegistry
from app.services.voice.turn import VoiceTurnService

logger = app_logger


class VoiceSession:
    def __init__(
        self,
        *,
        session_id: str,
        writer: SocketWriter,
        deps: VoiceProviders,
        close_socket: Callable[[], Awaitable[None]],
        resume_token: str | None = None,
        history: list[dict[str, str]] | None = None,
        registry: SessionRegistry,
        persistence: SessionRepository | None,
        vocabulary: VocabularyRepository | None,
        memory: MemoryRepository | None,
        vocabulary_embeddings: VocabularyEmbeddings | None = None,
        memory_embeddings: MemoryEmbeddings | None = None,
        lessons: LessonCatalog | None = None,
        lesson_repository: LessonRepository | None = None,
    ) -> None:
        self.session_id = session_id
        self.resume_token = resume_token or protocol.new_id()
        self._database_session_id = session_id
        self._persistence = persistence
        self.conversations = ConversationBuffer(
            history,
            max_messages=settings.LLM_MAX_HISTORY,
            persist_message=self._persist_message if persistence is not None else None,
        )
        self._registry = registry
        self.started = False
        self.closed = False
        self._disconnected = False

        self._writer = writer
        self._dispatcher = VoiceEventDispatcher(session_id, writer)
        self._deps = deps
        self._close_socket = close_socket
        self._memory = memory
        self._memory_embeddings = memory_embeddings
        self._memory_context = (
            MemoryContext(memory, embeddings=memory_embeddings) if memory is not None else None
        )
        self._lessons = lessons
        self._lesson_repository = lesson_repository
        # Set when this conversation is a lesson attempt; it then guides every reply.
        self._lesson: LessonRunner | None = None
        # Latest saved active time, which is also the lesson clock.
        self._active_seconds = 0
        # Live vocabulary suggestions need stored sessions and stored vocabulary vectors.
        self._suggestions = (
            VocabularySuggester(
                tasks=registry.tasks,
                llm=deps.create_llm(),
                embeddings=vocabulary_embeddings,
                vocabulary=vocabulary,
                persistence=persistence,
                send=self._send_vocabulary,
                send_regeneration=self._send_vocabulary_regeneration,
            )
            if persistence is not None and vocabulary is not None and vocabulary_embeddings is not None
            else None
        )
        self._vocabulary_context = (
            ActiveVocabularyContext(
                vocabulary, suggested=self._suggestions.current if self._suggestions is not None else None
            )
            if vocabulary is not None
            else None
        )
        self._turns = VoiceTurnService(
            session_id=session_id,
            deps=deps,
            sink=self._dispatcher,
            conversations=self.conversations,
            request_close=self.request_close,
            context=self._reply_context,
            on_reply_saved=self._on_reply_saved,
            lesson_card=self._lesson_card,
        )
        self._capture_service = CaptureService(
            session_id=session_id,
            providers=deps,
            sink=self._dispatcher,
            commit_user=self._commit_user,
            start_reply=self._turns.start,
            is_closed=lambda: self.closed,
        )
        self._performance = (
            PerformanceTracker(
                tasks=registry.tasks,
                persistence=persistence,
                evaluator=PerformanceEvaluator(deps.create_llm()),
                send=self._send_performance,
                send_failed=self._send_performance_failed,
                is_open=lambda: self._performance_target() is not None,
                on_saved=self._on_memory_saved if self._memory_context is not None else None,
            )
            if persistence is not None
            else None
        )
        self._titles = (
            AutoTitler(
                tasks=registry.tasks,
                persistence=persistence,
                writer=SessionTitleWriter(deps.create_llm()),
                send=self._send_title,
            )
            if persistence is not None
            else None
        )
        self._last_activity = time.monotonic()
        self._idle_task = asyncio.create_task(self._idle_loop())
        self._start_timeout_task = asyncio.create_task(self._start_timeout_loop())

    async def _reply_context(self) -> list[dict[str, str]]:
        """Extra system messages for each reply, loaded together; the lesson's state goes last.

        A lesson keeps one focus, so the general vocabulary list is left out of it.
        """
        sources = []
        if self._vocabulary_context is not None and self._lesson is None:
            sources.append(self._vocabulary_context.messages())
        if self._memory_context is not None:
            sources.append(self._memory_context.messages())
        if self._lesson is not None:
            sources.append(self._lesson.messages())
        results = await asyncio.gather(*sources)
        return [message for messages in results for message in messages]

    def _lesson_card(self, card: dict) -> dict | str:
        return self._lesson.review_card(card) if self._lesson is not None else card

    def _on_memory_saved(self) -> None:
        """An evaluation saved memory: reload it for the next reply and embed what is new."""
        self._memory_context.invalidate()
        if self._memory_embeddings is not None:
            with contextlib.suppress(RuntimeError):
                self._registry.tasks.start(self._memory_embeddings.backfill_quietly())

    # ------------------------------------------------------------------
    # Inbound events
    # ------------------------------------------------------------------

    async def handle_text(self, raw: str) -> None:
        self._touch()
        try:
            payload = decode_command(raw)
        except ValueError:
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
            await self._capture_service.stop(payload.get("capture_id"))
        elif kind == "user.text":
            await self._handle_user_text(payload)
        elif kind == "vocabulary.regenerate":
            if self._suggestions is None or self._lesson is not None:
                await self._send_vocabulary_regeneration("error", "Vocabulary suggestions are unavailable.")
            else:
                self._suggestions.regenerate(self.conversations.snapshot())
        elif kind == "turn.cancel":
            await self._handle_turn_cancel(payload)
        elif kind == "input.cancel":
            self._capture_service.cancel_input()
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
            app_logger.event("session.event.unknown", session_id=self.session_id, kind=kind)

    async def handle_binary(self, data: bytes) -> None:
        self._touch()
        try:
            frame = protocol.decode_audio_frame(data)
        except ProtocolError as error:
            await self._send_status("ready", message=f"Malformed audio frame: {error}")
            return
        if frame.kind == protocol.KIND_UTTERANCE_AUDIO:
            await self._capture_service.recording(capture_id=frame.stream_id, data=frame.payload)
        else:
            app_logger.event(
                "audio.frame.unexpected_kind",
                session_id=self.session_id,
                kind=frame.kind,
                level=logging.WARNING,
            )

    async def _handle_session_start(self, payload: dict) -> None:
        if self.started:
            await self._send_session_error(
                "already_started", "This session has already started.", close=False
            )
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
        client_capabilities = (
            payload.get("capabilities") if isinstance(payload.get("capabilities"), dict) else {}
        )
        # Visual cards are only prompted for clients that can render them.
        self._turns.ui_cards = client_capabilities.get("ui_cards") is True
        if self._persistence is not None and not await self._registry.claim_timing(self):
            await self._send_session_error(
                "session_in_use",
                "This session is already open in another tab. Close it before reconnecting.",
                close=True,
            )
            return
        try:
            tts = await self._turns.ensure_tts()
        except Exception as error:
            app_logger.error("voice.start.failed", exception=error, session_id=self.session_id)
            await self._send_session_error(
                "tts", "Speech could not be started. Check that the speech service is running.", close=True
            )
            return
        performance = None
        vocabulary = None
        lesson = None
        duration_seconds = 0
        if self._persistence is not None:
            try:
                saved_history = await self._persistence.start(
                    uuid.UUID(self._database_session_id), history_limit=settings.LLM_MAX_HISTORY
                )
                duration_seconds = await self._persistence.duration(uuid.UUID(self._database_session_id))
                if not restored and saved_history:
                    self.conversations.restore(saved_history)
                    restored = True
            except PersistenceError as error:
                await self._send_session_error("database", str(error), close=True)
                return
            self._active_seconds = duration_seconds
            # A lesson is known first: it changes what the evaluation remembers.
            lesson = await self._restore_lesson()
            performance = await self._restore_performance()
            await self._restore_titles()
            if self._suggestions is not None and self._lesson is None:
                vocabulary = await self._restore_vocabulary()
        self.started = True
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
                    {
                        "every": settings.PERFORMANCE_EVERY_LEARNER_MESSAGES,
                        "window": settings.PERFORMANCE_WINDOW,
                    }
                    if self._performance is not None
                    else None
                ),
                output={"encoding": "pcm_s16le", "sample_rate": tts.sample_rate, "channels": 1},
                capabilities={
                    "batch_stt": bool(self._deps.batch_stt_available()),
                    "active_time": self._persistence is not None,
                    "ui_cards": self._turns.ui_cards,
                },
                restored=restored,
                performance=performance,
                vocabulary=vocabulary,
                lesson=lesson,
                history=([_client_message(m) for m in self.history] if restored else None),
            )
        )
        app_logger.event(
            "session.ready",
            session_id=self.session_id,
            restored=restored,
            output_sample_rate=tts.sample_rate,
        )

    # ------------------------------------------------------------------
    # Capture and learner turns
    # ------------------------------------------------------------------

    async def _handle_capture_start(self, payload: dict) -> None:
        try:
            command = CaptureStartCommand.model_validate(payload)
        except ValueError:
            await self._send_status(
                "ready", message="capture.start needs a capture_id UUID and a valid mode."
            )
            return
        await self._capture_service.start(capture_id=command.capture_id, mime_type=command.mime_type)

    async def _handle_preferences(self, payload: dict) -> None:
        speed = speech_speed(payload.get("speech_speed"))
        if speed is None:
            await self._send_session_error(
                "preferences",
                f"speech_speed must be a number from {SPEECH_SPEED_MIN} to {SPEECH_SPEED_MAX}.",
                close=False,
            )
            return
        self._turns.speech_speed = speed

    async def _handle_turn_cancel(self, payload: dict) -> None:
        turn = self._turns.active_turn
        if turn is None or (payload.get("turn_id") and payload["turn_id"] != turn.turn_id):
            app_logger.event("turn.cancel.unmatched", session_id=self.session_id)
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
        if self._titles is not None:
            self._titles.on_learner_message()
        if self._suggestions is not None:
            self._suggestions.on_learner_message(text)
        history = self.conversations.snapshot()
        tutor_text = next(
            (message["content"] for message in reversed(history[:-1]) if message["role"] == "assistant"), ""
        )
        if self._memory_context is not None:
            self._memory_context.on_learner_message(text, tutor_text)
        if self._lesson is not None:
            self._lesson.on_learner_message(text, tutor_text)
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

    def _performance_target(self) -> RegisteredSession | None:
        """This socket, or the one that replaced it after a reconnect mid-evaluation."""
        if not self.closed:
            return self
        return self._registry.live_for_database(self._database_session_id)

    async def _send_performance(self, performance: dict) -> None:
        if target := self._performance_target():
            await target.send_performance(performance)

    async def _send_performance_failed(self) -> None:
        if target := self._performance_target():
            await target.send_performance_failed()

    async def send_performance(self, performance: dict) -> None:
        await self._writer.send_control(
            protocol.event("performance.updated", session_id=self.session_id, performance=performance)
        )

    async def send_performance_failed(self) -> None:
        await self._writer.send_control(protocol.event("performance.failed", session_id=self.session_id))

    # ------------------------------------------------------------------
    # Session title
    # ------------------------------------------------------------------

    async def _restore_titles(self) -> None:
        """Name an untitled session once; titles must never block a session."""
        database_id = uuid.UUID(self._database_session_id)
        try:
            titled, learner_messages = await self._persistence.title_state(database_id)
        except PersistenceError:
            titled, learner_messages = True, 0
        self._titles.restore(database_id, titled=titled, learner_messages=learner_messages)

    async def _send_title(self, record: SessionRecord) -> None:
        if target := self._performance_target():
            await target.send_session_title(record)

    async def send_session_title(self, record: SessionRecord) -> None:
        await self._writer.send_control(
            protocol.event(
                "session.titled",
                session_id=self.session_id,
                database_session_id=str(record["id"]),
                title=record["title"],
                summary=record["summary"],
            )
        )

    # ------------------------------------------------------------------
    # Live vocabulary suggestions
    # ------------------------------------------------------------------

    async def _restore_vocabulary(self) -> dict | None:
        """Saved suggestions for the client; suggestions must never block a session."""
        database_id = uuid.UUID(self._database_session_id)
        try:
            stored = await self._persistence.vocabulary_state(database_id)
        except PersistenceError:
            stored = None
        suggestions = self._suggestions.restore(database_id, stored)
        if suggestions is None and self.history:
            # A resumed conversation without suggestions gets them without waiting for a reply.
            self._suggestions.on_reply(self.history)
        return suggestions

    def _on_reply_saved(self) -> None:
        history = self.conversations.snapshot()
        if self._lesson is not None:
            self._lesson.on_reply_saved(history[-1].get("parts") or [] if history else [])
        elif self._suggestions is not None:
            self._suggestions.on_reply(history)

    async def _send_vocabulary(self, suggestions: dict) -> None:
        if target := self._performance_target():
            await target.send_vocabulary(suggestions)

    async def send_vocabulary(self, suggestions: dict) -> None:
        await self._writer.send_control(
            protocol.event("vocabulary.suggestions", session_id=self.session_id, **suggestions)
        )

    async def _send_vocabulary_regeneration(self, status: str, message: str | None) -> None:
        await self._writer.send_control(
            protocol.event(
                "vocabulary.regeneration", session_id=self.session_id, status=status, message=message
            )
        )

    # ------------------------------------------------------------------
    # Lessons
    # ------------------------------------------------------------------

    async def _restore_lesson(self) -> dict | None:
        """Guide this conversation as a lesson when it is a lesson attempt; never blocks a session."""
        self._lesson = None
        if self._lessons is None or self._lesson_repository is None:
            return None
        database_id = uuid.UUID(self._database_session_id)
        try:
            attempt = await self._lesson_repository.attempt_for_session(database_id)
            spec = await self._lessons.get(attempt["lesson_id"]) if attempt is not None else None
        except LessonStorageError:
            return None
        if attempt is None or spec is None:
            return None
        mistakes = []
        if self._memory is not None and spec.patterns:
            with contextlib.suppress(MemoryStorageError):
                # Broad patterns such as word choice hold unrelated mistakes too: keep the lesson's own.
                mistakes = relevant_mistakes(spec, await self._memory.mistake_examples(spec.patterns, 30), 3)
        if self._memory_context is not None:
            self._memory_context.include_mistakes = False
        if self._performance is not None:
            self._performance.collect_memories = False
        self._lesson = LessonRunner(
            spec=spec,
            attempt=attempt,
            tasks=self._registry.tasks,
            assessor=LessonAssessor(self._deps.create_llm()),
            repository=self._lesson_repository,
            send=self._send_lesson_state,
            elapsed_seconds=lambda: self._active_seconds,
            mistakes=mistakes,
        )
        return self._lesson.state()

    async def _send_lesson_state(self, state: dict) -> None:
        if target := self._performance_target():
            await target.send_lesson_state(state)

    async def send_lesson_state(self, state: dict) -> None:
        await self._writer.send_control(
            protocol.event("lesson.state", session_id=self.session_id, lesson=state)
        )

    @property
    def history(self) -> list[dict[str, str]]:
        """Compatibility view; conversation state is owned by ConversationBuffer."""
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
        self._capture_service.supersede()
        if not await self._commit_user(value):
            return
        await self._turns.start(input_id=payload.get("request_id"))

    # ------------------------------------------------------------------
    # Playback reports, reset, stop, idle
    # ------------------------------------------------------------------

    async def _handle_playback(self, payload: dict) -> None:
        app_logger.event(
            f"playback.{payload['type'].split('.', 1)[1]}",
            session_id=self.session_id,
            turn_id=payload.get("turn_id"),
            played_ms=payload.get("played_ms"),
            client_ts_ms=payload.get("client_ts_ms"),
        )

    async def _duration_error(self, code: str, message: str) -> None:
        await self._writer.send_control(
            protocol.event(
                "session.duration.error",
                session_id=self.session_id,
                database_session_id=self._database_session_id,
                code=code,
                message=message,
            )
        )

    def _validate_timing(self, payload: dict) -> int:
        if not self.started or self.closed or self._persistence is None:
            raise DurationError("Active time requires a started, active practice session.")
        if (
            payload.get("session_id") != self.session_id
            or payload.get("database_session_id") != self._database_session_id
            or payload.get("protocol_version") != protocol.PROTOCOL_VERSION
        ):
            raise DurationError("The timing event does not match this practice session.")
        try:
            return validate_duration(payload.get("duration_seconds"))
        except InvalidDuration as error:
            raise DurationError(str(error)) from error

    async def _save_duration(self, payload: dict, *, final: bool = False) -> bool:
        try:
            total = self._validate_timing(payload)
        except DurationError as error:
            await self._duration_error("invalid_timing", str(error))
            return False
        async with self._registry.timing_writer(self) as owns_writer:
            if not owns_writer:
                await self._duration_error(
                    "writer_lost", "This socket no longer owns practice timing. Reconnect to continue."
                )
                return False
            try:
                identity = uuid.UUID(self._database_session_id)
                if final:
                    saved = await self._persistence.complete(identity, total)
                else:
                    saved = await self._persistence.update_duration(identity, total)
                if isinstance(saved, int):
                    self._active_seconds = max(self._active_seconds, saved)
            except PersistenceError as error:
                await self._duration_error(
                    "session_inactive" if isinstance(error, DurationError) else "database", str(error)
                )
                return False
            await self._writer.send_control(
                protocol.event(
                    "session.duration.saved",
                    session_id=self.session_id,
                    database_session_id=self._database_session_id,
                    duration_seconds=saved,
                    **({"final": True, "action": payload["type"]} if final else {}),
                )
            )
        return True

    async def _handle_duration(self, payload: dict) -> None:
        await self._save_duration(payload)

    async def _prepare_completion(self, payload: dict) -> bool:
        if self._persistence is not None:
            try:
                self._validate_timing(payload)
            except DurationError as error:
                await self._duration_error("invalid_timing", str(error))
                return False
        # Interrupted tutor text must commit before its parent becomes completed.
        self._capture_service.invalidate_batch()
        await self._turns.cancel(payload["type"].split(".")[1])
        return True

    async def _handle_reset(self, payload: dict) -> None:
        if not await self._prepare_completion(payload):
            return
        if self._persistence is not None and not await self._save_duration(payload, final=True):
            return
        await self._registry.release_timing(self)
        self._registry.conversations.discard(self.resume_token)
        await self._capture_service.reset()
        await self._turns.drop_tts()
        self.conversations.clear()
        self._database_session_id = protocol.new_id()
        self.resume_token = protocol.new_id()
        if self._performance is not None:
            self._performance.cancel()
            self._performance.restore(uuid.UUID(self._database_session_id), 0)
        if self._titles is not None:
            self._titles.cancel()
        if self._suggestions is not None:
            self._suggestions.cancel()
        if self._memory_context is not None:
            # Pick up mistakes remembered during the conversation that just ended.
            self._memory_context.invalidate()
            self._memory_context.cancel()
            self._memory_context.include_mistakes = True
        if self._performance is not None:
            self._performance.collect_memories = True
        self._lesson = None
        self._active_seconds = 0
        await self._set_status("ready")
        # Reset starts a distinct durable session and delivers its own baseline.
        self.started = False
        await self._handle_session_start(
            {
                "protocol_version": protocol.PROTOCOL_VERSION,
            }
        )
        app_logger.event("session.reset", session_id=self.session_id)

    async def _handle_stop(self, payload: dict) -> None:
        if not await self._prepare_completion(payload):
            return
        if self._persistence is not None and not await self._save_duration(payload, final=True):
            return
        await self._writer.drain()
        app_logger.event("session.stopped", session_id=self.session_id)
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
                if self._turns.active_turn is not None or self._capture_service.busy:
                    continue
                if time.monotonic() - self._last_activity < settings.VOICE_SESSION_IDLE_TIMEOUT_SECONDS:
                    continue
                app_logger.event("session.idle_timeout", session_id=self.session_id)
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
            self._registry.conversations.store(
                self.resume_token, self.history, database_session_id=self._database_session_id
            )
        await self._shutdown(reason="disconnect", keep_history=True)
        self._registry.conversations.refresh(self.resume_token, self.history)

    async def _shutdown(self, *, reason: str, keep_history: bool) -> None:
        # Run every cleanup even if one provider or persistence operation fails.
        async with contextlib.AsyncExitStack() as cleanup:
            if not keep_history:
                cleanup.callback(self.conversations.clear)
            cleanup.push_async_callback(self._turns.drop_tts)
            cleanup.push_async_callback(self._turns.cancel, reason)
            cleanup.push_async_callback(self._stop_lifecycle_tasks)
            if self._memory_context is not None:
                cleanup.callback(self._memory_context.cancel)
            await self._capture_service.close()

    async def _stop_lifecycle_tasks(self) -> None:
        tasks = [
            task
            for task in (self._idle_task, self._start_timeout_task)
            if task is not None and task is not asyncio.current_task()
        ]
        self._idle_task = self._start_timeout_task = None
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def _touch(self) -> None:
        self._last_activity = time.monotonic()

    async def _set_status(
        self, state: str, message: str | None = None, capture_id: str | None = None
    ) -> None:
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
        app_logger.event(
            "session.error", session_id=self.session_id, code=code, message=message, level=logging.WARNING
        )
        if close:
            await self._writer.drain()
            await self.request_close()


def _client_message(message: dict) -> dict:
    item = {"role": message["role"], "text": message["content"]}
    if message.get("parts"):
        item["parts"] = message["parts"]
    return item
