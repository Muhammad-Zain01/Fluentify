"""Conversation persistence contracts and opt-in PostgreSQL integration tests."""

import os
import unittest
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker
from support.providers import voice_providers

from app.contracts.persistence import PersistenceError
from app.controllers.voice_session import VoiceSession
from app.lib.database import engine
from app.models import Message, Session
from app.repositories.sessions import SessionRepository
from app.services.voice.conversation import ConversationBuffer, ConversationResumeStore
from app.services.voice.registry import SessionRegistry
from app.services.voice.turn import VoiceTurnService


class ConversationPersistenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_failed_write_does_not_update_llm_history(self):
        persist = AsyncMock(side_effect=PersistenceError("Cannot save conversation."))
        history = ConversationBuffer(persist_message=persist)
        with self.assertRaises(PersistenceError):
            await history.commit("user", "Hello")
        self.assertEqual(history.snapshot(), [])

    async def test_partial_text_is_saved_while_context_keeps_interruption_marker(self):
        persist = AsyncMock()
        history = ConversationBuffer(persist_message=persist)
        await history.commit("assistant", "[interrupted]", persisted_content="Hello there")
        persist.assert_awaited_once_with("assistant", "Hello there")
        self.assertEqual(history.snapshot()[0]["content"], "[interrupted]")

    async def test_voice_lifecycle_persists_and_preserves_id_on_resume(self):
        persistence = Mock(spec=SessionRepository)
        persistence.start.return_value = []
        persistence.duration.return_value = 0
        persistence.performance_state.return_value = (None, 0)
        persistence.title_state.return_value = (True, 0)
        writer = Mock()
        writer.send_control = AsyncMock()
        writer.drain = AsyncMock()
        registry = SessionRegistry()

        def make_session():
            session = VoiceSession(
                session_id=str(uuid4()),
                writer=writer,
                deps=voice_providers(create_llm=Mock),
                close_socket=AsyncMock(),
                registry=registry,
                persistence=persistence,
                vocabulary=None,
                memory=None,
            )
            # Exercise persistence without loading real LLM or speech providers.
            session._turns = Mock(spec=VoiceTurnService)
            session._turns.ensure_tts = AsyncMock(return_value=Mock(sample_rate=24000))
            session._turns.cancel = AsyncMock()
            session._turns.drop_tts = AsyncMock()
            session._turns.start = AsyncMock()
            self.addAsyncCleanup(session.on_disconnect)
            return session

        first = make_session()
        await first.handle_event({"type": "session.start", "protocol_version": 1})
        database_id = first._database_session_id
        await first.handle_event({"type": "user.text", "text": "Hello"})
        first._turns.start.assert_awaited_once()
        await first.conversations.commit("assistant", "Hi there")
        token = first.resume_token
        await first.on_disconnect()

        second = make_session()
        await second.handle_event({"type": "session.start", "protocol_version": 1, "resume_token": token})
        self.assertEqual(second._database_session_id, database_id)
        self.assertNotEqual(second.resume_token, token)
        self.assertEqual(persistence.append_message.await_count, 2)
        await second.handle_event(
            {
                "type": "session.reset",
                "protocol_version": 1,
                "session_id": second.session_id,
                "database_session_id": second.database_session_id,
                "duration_seconds": 0,
            }
        )
        persistence.complete.assert_awaited_once_with(UUID(database_id), 0)
        self.assertNotEqual(second._database_session_id, database_id)
        self.assertEqual(second.history, [])
        await second._commit_user("A new conversation")
        self.assertEqual(persistence.append_message.await_count, 3)

    async def test_database_history_is_recovered_without_a_resume_snapshot(self):
        persistence = Mock(spec=SessionRepository)
        persistence.start.return_value = [{"role": "user", "content": "Earlier message"}]
        persistence.duration.return_value = 0
        persistence.performance_state.return_value = (None, 0)
        persistence.title_state.return_value = (True, 0)
        writer = Mock()
        writer.send_control = AsyncMock()
        writer.drain = AsyncMock()
        identity = uuid4()
        session = VoiceSession(
            session_id=str(uuid4()),
            writer=writer,
            deps=voice_providers(create_llm=Mock),
            close_socket=AsyncMock(),
            persistence=persistence,
            registry=SessionRegistry(),
            vocabulary=None,
            memory=None,
        )
        session._turns = Mock(spec=VoiceTurnService)
        session._turns.ensure_tts = AsyncMock(return_value=Mock(sample_rate=24000))
        session._turns.cancel = AsyncMock()
        self.addAsyncCleanup(session.on_disconnect)
        await session.handle_event(
            {"type": "session.start", "protocol_version": 1, "database_session_id": str(identity)}
        )
        self.assertEqual(session.history, persistence.start.return_value)
        self.assertEqual(session._database_session_id, str(identity))
        ready = writer.send_control.call_args.args[0]
        self.assertTrue(ready["restored"])
        self.assertEqual(ready["history"], [{"role": "user", "text": "Earlier message"}])

    async def test_database_failure_is_reported_without_generating_reply(self):
        persistence = Mock(spec=SessionRepository)
        persistence.append_message.side_effect = PersistenceError("Cannot save conversation.")
        writer = Mock()
        writer.send_control = AsyncMock()
        session = VoiceSession(
            session_id=str(uuid4()),
            writer=writer,
            deps=voice_providers(create_llm=Mock),
            close_socket=AsyncMock(),
            persistence=persistence,
            registry=SessionRegistry(),
            vocabulary=None,
            memory=None,
        )
        session._turns = Mock(spec=VoiceTurnService)
        session._turns.cancel = AsyncMock()
        session._turns.start = AsyncMock()
        self.addAsyncCleanup(session.on_disconnect)
        session.started = True
        await session.handle_event({"type": "user.text", "text": "Hello"})
        self.assertEqual(session.history, [])
        session._turns.start.assert_not_awaited()
        self.assertEqual(writer.send_control.call_args.args[0]["message"], "Cannot save conversation.")


class ResumeIdentityTests(unittest.TestCase):
    def test_resume_snapshot_carries_database_identity_once(self):
        store = ConversationResumeStore()
        identity = str(uuid4())
        store.store("token", [{"role": "user", "content": "Hello"}], database_session_id=identity)
        snapshot = store.claim_snapshot("token")
        self.assertEqual(snapshot.database_session_id, identity)
        self.assertIsNone(store.claim_snapshot("token"))
        store.refresh("token", [])
        self.assertIsNone(store.claim_snapshot("token"))


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in local PostgreSQL checks")
class PostgresPersistenceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connection = await engine.connect()
        self.transaction = await self.connection.begin()
        self.factory = async_sessionmaker(
            bind=self.connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        self.persistence = SessionRepository(self.factory)
        self.identity = uuid4()

    async def asyncTearDown(self):
        try:
            await self.transaction.rollback()
        finally:
            await self.connection.close()
            await engine.dispose()

    async def test_persistence_order_defaults_and_completion(self):
        await self.persistence.start(self.identity)
        await self.persistence.start(self.identity)
        for role, content in (("user", "Hello"), ("assistant", "Hi"), ("user", "How are you?")):
            await self.persistence.append_message(self.identity, role, content)
        async with self.factory() as session:
            saved = await session.get(Session, self.identity)
            messages = (
                await session.scalars(
                    select(Message)
                    .where(Message.session_id == self.identity)
                    .order_by(Message.sequence_number)
                )
            ).all()
            self.assertEqual(saved.status, "active")
            self.assertIsNotNone(saved.created_at.tzinfo)
            self.assertIsNotNone(saved.started_at.tzinfo)
            self.assertIsNone(saved.ended_at)
            self.assertEqual(saved.duration_seconds, 0)
            self.assertEqual([item.sequence_number for item in messages], [1, 2, 3])
            self.assertEqual([item.content for item in messages], ["Hello", "Hi", "How are you?"])
        await self.persistence.complete(self.identity, 0)
        with self.assertRaises(PersistenceError):
            await self.persistence.start(self.identity)
        with self.assertRaises(PersistenceError):
            await self.persistence.append_message(self.identity, "user", "Too late")
        async with self.factory() as session:
            saved = await session.get(Session, self.identity)
            self.assertEqual(saved.status, "completed")
            self.assertIsNotNone(saved.ended_at)
            self.assertEqual(saved.duration_seconds, 0)

    async def test_message_and_session_constraints_and_cascade(self):
        await self.persistence.start(self.identity)
        await self.persistence.append_message(self.identity, "user", "Valid message")
        for fields in (
            {"sequence_number": 0, "role": "user"},
            {"sequence_number": 2, "role": "system"},
            {"sequence_number": 1, "role": "assistant"},
            {"sequence_number": 2, "role": "user", "session_id": uuid4()},
        ):
            with self.subTest(fields=list(fields)):
                with self.assertRaises(IntegrityError):
                    async with self.factory.begin() as session:
                        data = {"session_id": self.identity, "content": "Invalid fixture", **fields}
                        session.add(Message(**data))
        for fields in ({"status": "invalid"}, {"duration_seconds": -1}):
            with self.assertRaises(IntegrityError):
                async with self.factory.begin() as session:
                    session.add(Session(**fields))
        # Delete only this test's new UUID inside the outer rollback transaction.
        async with self.factory.begin() as session:
            await session.execute(delete(Session).where(Session.id == self.identity))
            remaining = await session.scalar(
                select(func.count()).select_from(Message).where(Message.session_id == self.identity)
            )
            self.assertEqual(remaining, 0)

    async def test_performance_window_rotation_and_pending_count(self):
        from datetime import UTC, datetime

        from app.domain.performance import PerformanceSnapshot, Scores

        def snapshot(through, grammar):
            return PerformanceSnapshot(
                mistakes=[],
                scores=Scores(grammar=grammar),
                summary="s",
                evaluated_through=through,
                created_at=datetime.now(UTC),
            )

        await self.persistence.start(self.identity)
        for index in range(1, 7):
            await self.persistence.append_message(
                self.identity, "user" if index % 2 else "assistant", f"m{index}"
            )
        self.assertEqual(await self.persistence.performance_state(self.identity), (None, 3))

        def rows(batch):
            return [(m.role, m.content, m.sequence_number, m.assessed) for m in batch]

        # Two learner messages after the checkpoint, the tutor reply between them,
        # and one earlier message to fill the window as context.
        batch = await self.persistence.evaluation_batch(self.identity, after=2, learner_limit=2, window=4)
        self.assertEqual(
            rows(batch),
            [
                ("assistant", "m2", 2, False),
                ("user", "m3", 3, True),
                ("assistant", "m4", 4, True),
                ("user", "m5", 5, True),
            ],
        )
        batch = await self.persistence.evaluation_batch(self.identity, after=0, learner_limit=5, window=3)
        self.assertEqual([m.sequence_number for m in batch], [1, 2, 3, 4, 5])
        self.assertEqual(
            await self.persistence.evaluation_batch(self.identity, after=5, learner_limit=5, window=10), []
        )

        first = await self.persistence.save_performance(self.identity, snapshot(4, 50))
        self.assertIsNone(first.previous)
        second = await self.persistence.save_performance(self.identity, snapshot(6, 70))
        self.assertEqual(second.previous.scores.grammar, 50)
        self.assertEqual(second.current.scores.grammar, 70)
        self.assertIsNone(await self.persistence.save_performance(self.identity, snapshot(6, 10)))

        listed = await self.persistence.get_session(self.identity)
        self.assertEqual(listed["scores"], {"grammar": 70, "vocabulary": None, "fluency": None})
        stored, pending = await self.persistence.performance_state(self.identity)
        self.assertEqual(stored, second)
        self.assertEqual(pending, 0)
        await self.persistence.append_message(self.identity, "user", "m7")
        self.assertEqual((await self.persistence.performance_state(self.identity))[1], 1)

    async def test_titles_fill_once_and_learner_titles_win(self):
        from app.contracts.persistence import SessionNotFound
        from app.domain.sessions import SessionTitle

        await self.persistence.start(self.identity)
        self.assertEqual(await self.persistence.title_state(self.identity), (False, 0))
        self.assertIsNone((await self.persistence.get_session(self.identity))["scores"])
        for index in range(1, 4):
            await self.persistence.append_message(
                self.identity, "user" if index % 2 else "assistant", f"m{index}"
            )
        self.assertEqual(await self.persistence.title_state(self.identity), (False, 2))
        transcript = await self.persistence.title_transcript(self.identity, limit=2)
        self.assertEqual([item["content"] for item in transcript], ["m2", "m3"])

        first = SessionTitle(title="Weekend Plans", summary="Talked about the weekend.")
        saved = await self.persistence.save_title(self.identity, first, replace=False)
        self.assertEqual(
            (saved["title"], saved["summary"], saved["message_count"]), (first.title, first.summary, 3)
        )
        # An automatic title never replaces an existing one.
        second = SessionTitle(title="Something Else", summary=None)
        self.assertIsNone(await self.persistence.save_title(self.identity, second, replace=False))
        renamed = await self.persistence.rename(self.identity, "My Own Title")
        self.assertEqual((renamed["title"], renamed["summary"]), ("My Own Title", first.summary))
        regenerated = await self.persistence.save_title(self.identity, second, replace=True)
        self.assertEqual((regenerated["title"], regenerated["summary"]), ("Something Else", None))
        self.assertEqual((await self.persistence.get_session(self.identity))["title"], "Something Else")

        await self.persistence.delete_session(self.identity)
        self.assertEqual(await self.persistence.title_state(self.identity), (False, 0))

        missing = uuid4()
        for operation in (
            self.persistence.delete_session(missing),
            self.persistence.get_session(missing),
            self.persistence.rename(missing, "Title"),
            self.persistence.title_transcript(missing, limit=5),
            self.persistence.save_title(missing, first, replace=True),
        ):
            with self.assertRaises(SessionNotFound):
                await operation

    async def test_context_trimming_does_not_remove_saved_messages(self):
        async def persist(role, content):
            await self.persistence.append_message(self.identity, role, content)

        history = ConversationBuffer(max_messages=2, persist_message=persist)
        for number in range(5):
            await history.commit("user", str(number))
        self.assertEqual(len(history), 2)
        async with self.factory() as session:
            count = await session.scalar(
                select(func.count()).select_from(Message).where(Message.session_id == self.identity)
            )
            self.assertEqual(count, 5)
        recovered = await self.persistence.start(self.identity, history_limit=2)
        self.assertEqual([message["content"] for message in recovered], ["3", "4"])

    async def test_create_and_list_session_message_count(self):
        record = await self.persistence.create_session("Fixture session")
        self.assertEqual(record["status"], "active")
        self.assertEqual(record["message_count"], 0)
        await self.persistence.append_message(record["id"], "user", "Fixture message")
        records = await self.persistence.list_sessions()
        saved = next(item for item in records if item["id"] == record["id"])
        self.assertEqual(saved["title"], "Fixture session")
        self.assertEqual(saved["message_count"], 1)

    async def test_lists_and_details_resolve_lessons_and_reviews_from_their_attempts(self):
        from app.repositories.lessons import LessonRepository

        ordinary = await self.persistence.create_session("Lesson: this is actually a normal chat")
        self.assertIsNone(ordinary["lesson_id"])
        lessons = LessonRepository(self.factory)
        expected = {ordinary["id"]: None}
        for kind in ("lesson", "review"):
            attempt = await lessons.start_attempt(
                lesson_id="linking-ideas",
                title="A renamed exercise",
                kind=kind,
                plan_item_id=None,
                phase="check",
                target_patterns=[],
                state={},
                result={},
            )
            session_id = attempt["session_id"]
            expected[session_id] = "linking-ideas"
            await self.persistence.append_message(session_id, "user", "A fixture answer.")
            detail = await self.persistence.get_session(session_id)
            self.assertEqual(detail["lesson_id"], "linking-ideas")
            self.assertEqual(detail["message_count"], 1)
            renamed = await self.persistence.rename(session_id, "Custom title without a lesson prefix")
            self.assertEqual(renamed["lesson_id"], "linking-ideas")
        listed = [item for item in await self.persistence.list_sessions() if item["id"] in expected]
        self.assertEqual(len(listed), 3, "joining attempts must not duplicate sessions")
        for item in listed:
            self.assertEqual(item["lesson_id"], expected[item["id"]])

    async def test_real_voice_turn_and_reconnect_preserve_stored_messages(self):
        from types import SimpleNamespace

        from support import voice as fixtures

        from app.lib.socket_writer import SocketWriter

        sent, calls = [], []
        deps, client = fixtures.make_deps(calls)
        registry = SessionRegistry()
        writer = SocketWriter(
            SimpleNamespace(send_json=fixtures.sender(sent), send_bytes=fixtures.sender(sent))
        )
        first = VoiceSession(
            session_id=str(self.identity),
            writer=writer,
            deps=deps,
            close_socket=AsyncMock(),
            registry=registry,
            persistence=self.persistence,
            vocabulary=None,
            memory=None,
        )
        second = None
        try:
            await first.handle_event({"type": "session.start", "protocol_version": 1})
            await first.handle_event({"type": "user.text", "text": "Hello"})
            await first._turns.active_turn.task
            await writer.drain()
            self.assertTrue(any(isinstance(item, dict) and item["type"] == "turn.completed" for item in sent))
            async with self.factory() as session:
                messages = (
                    await session.scalars(
                        select(Message)
                        .where(Message.session_id == self.identity)
                        .order_by(Message.sequence_number)
                    )
                ).all()
                self.assertEqual([item.role for item in messages], ["user", "assistant"])
                self.assertEqual(messages[0].content, "Hello")
                self.assertEqual(messages[1].content, first.history[1]["content"])
            await first.on_disconnect()
            second = VoiceSession(
                session_id=str(uuid4()),
                writer=writer,
                deps=deps,
                close_socket=AsyncMock(),
                registry=registry,
                persistence=self.persistence,
                vocabulary=None,
                memory=None,
            )
            await second.handle_event(
                {"type": "session.start", "protocol_version": 1, "resume_token": first.resume_token}
            )
            self.assertEqual(second._database_session_id, str(self.identity))
            await second.handle_event(
                {
                    "type": "session.reset",
                    "protocol_version": 1,
                    "session_id": second.session_id,
                    "database_session_id": second.database_session_id,
                    "duration_seconds": 0,
                }
            )
            async with self.factory() as session:
                self.assertEqual((await session.get(Session, self.identity)).status, "completed")
                count = await session.scalar(
                    select(func.count()).select_from(Message).where(Message.session_id == self.identity)
                )
                self.assertEqual(count, 2)
            await second.handle_event({"type": "user.text", "text": "New conversation"})
            await second._turns.active_turn.task
            await second.handle_event(
                {
                    "type": "session.stop",
                    "protocol_version": 1,
                    "session_id": second.session_id,
                    "database_session_id": second.database_session_id,
                    "duration_seconds": 0,
                }
            )
            async with self.factory() as session:
                saved = await session.get(Session, UUID(second._database_session_id))
                self.assertEqual(saved.status, "completed")
                self.assertIsNotNone(saved.ended_at)
                self.assertEqual(saved.duration_seconds, 0)
        finally:
            await first.on_disconnect()
            if second is not None:
                await second.on_disconnect()
            await writer.close()
            await client.aclose()
