"""Timing protocol contracts and isolated PostgreSQL migration/storage checks."""

import asyncio
import os
import unittest
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from support.database import EmptySchemaTest
from support.providers import voice_providers

from app.contracts.persistence import DurationError, PersistenceError
from app.controllers.voice_session import VoiceSession
from app.lib.database import database_url
from app.models import Session
from app.repositories.sessions import SessionRepository
from app.services.voice.registry import SessionRegistry


class TimingProtocolTests(unittest.IsolatedAsyncioTestCase):
    def make_session(self, registry=None, persistence=None):
        persistence = persistence or Mock(spec=SessionRepository)
        persistence.start.return_value = []
        persistence.duration.return_value = 60
        persistence.performance_state.return_value = (None, 0)
        persistence.title_state.return_value = (True, 0)
        persistence.update_duration.return_value = 65
        persistence.complete.return_value = 70
        writer = Mock(send_control=AsyncMock(), drain=AsyncMock())
        session = VoiceSession(
            session_id=str(uuid4()),
            writer=writer,
            deps=voice_providers(create_llm=Mock),
            close_socket=AsyncMock(),
            registry=registry or SessionRegistry(),
            persistence=persistence,
            vocabulary=None,
            memory=None,
        )
        session._turns = Mock(
            ensure_tts=AsyncMock(return_value=Mock(sample_rate=24000)),
            cancel=AsyncMock(),
            drop_tts=AsyncMock(),
        )
        self.addAsyncCleanup(session.on_disconnect)
        return session, writer, persistence

    async def start(self, session, database_id=None):
        await session.handle_event(
            {
                "type": "session.start",
                "protocol_version": 1,
                **({"database_session_id": database_id} if database_id else {}),
            }
        )

    def checkpoint(self, session, total=65, kind="session.duration.update"):
        return {
            "type": kind,
            "protocol_version": 1,
            "session_id": session.session_id,
            "database_session_id": session.database_session_id,
            "duration_seconds": total,
        }

    def events(self, writer, kind):
        return [call.args[0] for call in writer.send_control.call_args_list if call.args[0]["type"] == kind]

    async def test_ready_baseline_and_acknowledgement_after_write(self):
        session, writer, persistence = self.make_session()
        await self.start(session)
        ready = self.events(writer, "session.ready")[0]
        self.assertEqual(ready["duration_seconds"], 60)
        self.assertTrue(ready["capabilities"]["active_time"])
        self.assertIn("batch_stt", ready["capabilities"])
        write_started, finish_write = asyncio.Event(), asyncio.Event()

        async def save(*_):
            write_started.set()
            await finish_write.wait()
            return 65

        persistence.update_duration.side_effect = save
        saving = asyncio.create_task(session.handle_event(self.checkpoint(session)))
        await write_started.wait()
        self.assertEqual(self.events(writer, "session.duration.saved"), [])
        finish_write.set()
        await saving
        persistence.update_duration.assert_awaited_once_with(UUID(session.database_session_id), 65)
        self.assertEqual(self.events(writer, "session.duration.saved")[0]["duration_seconds"], 65)

    async def test_reject_invalid_totals_and_foreign_bindings_without_writes(self):
        session, writer, persistence = self.make_session()
        await session.handle_event(self.checkpoint(session))
        await self.start(session)
        for total in [True, False, -1, 2_147_483_648, 1.1, "65", None]:
            await session.handle_event(self.checkpoint(session, total))
        for field, value in [
            ("session_id", str(uuid4())),
            ("database_session_id", str(uuid4())),
            ("protocol_version", 2),
        ]:
            await session.handle_event({**self.checkpoint(session), field: value})
        persistence.update_duration.assert_not_awaited()
        self.assertEqual(len(self.events(writer, "session.duration.error")), 11)
        self.assertFalse(session.closed)

    async def test_database_failure_is_nonfatal_and_retry_acknowledges_actual_total(self):
        session, writer, persistence = self.make_session()
        await self.start(session)
        persistence.update_duration.side_effect = [PersistenceError("Save failed"), 70]
        await session.handle_event(self.checkpoint(session))
        self.assertEqual(self.events(writer, "session.duration.saved"), [])
        self.assertEqual(self.events(writer, "session.duration.error")[0]["code"], "database")
        await session.handle_event(self.checkpoint(session, 62))
        self.assertEqual(self.events(writer, "session.duration.saved")[0]["duration_seconds"], 70)
        self.assertFalse(session.closed)

    async def test_second_writer_rejected_and_old_socket_cannot_save_after_replacement(self):
        registry = SessionRegistry()
        first, _, _ = self.make_session(registry)
        await self.start(first)
        second, writer, persistence = self.make_session(registry)
        await self.start(second, first.database_session_id)
        self.assertEqual(self.events(writer, "session.error")[0]["code"], "session_in_use")
        persistence.start.assert_not_awaited()
        await first.on_disconnect()
        third, _, _ = self.make_session(registry)
        await self.start(third, first.database_session_id)
        self.assertTrue(third.started)
        # Even a stale socket mistakenly reporting itself open must fail ownership.
        first.closed = False
        await first.handle_event(self.checkpoint(first))
        first._persistence.update_duration.assert_not_awaited()
        self.assertTrue(third.started)

    async def test_replacement_waits_for_old_writer_commit(self):
        registry = SessionRegistry()
        first, _, persistence = self.make_session(registry)
        await self.start(first)
        entered, finish = asyncio.Event(), asyncio.Event()

        async def save(*_):
            entered.set()
            await finish.wait()
            return 65

        persistence.update_duration.side_effect = save
        saving = asyncio.create_task(first.handle_event(self.checkpoint(first)))
        await entered.wait()
        closing = asyncio.create_task(first.on_disconnect())
        second, _, _ = self.make_session(registry)
        claiming = asyncio.create_task(self.start(second, first.database_session_id))
        await asyncio.sleep(0)
        self.assertFalse(claiming.done())
        finish.set()
        await asyncio.gather(saving, closing, claiming)
        self.assertTrue(second.started)

    async def test_final_reset_ack_precedes_new_ready_and_failed_completion_keeps_session(self):
        session, writer, persistence = self.make_session()
        await self.start(session)
        old_id = session.database_session_id
        persistence.complete.side_effect = PersistenceError("Save failed")
        await session.handle_event(self.checkpoint(session, 70, "session.reset"))
        self.assertEqual(session.database_session_id, old_id)
        self.assertEqual(len(self.events(writer, "session.ready")), 1)
        self.assertEqual(self.events(writer, "session.duration.saved"), [])
        persistence.complete.side_effect = None
        persistence.duration.return_value = 0
        await session.handle_event(self.checkpoint(session, 70, "session.reset"))
        persistence.complete.assert_awaited_with(UUID(old_id), 70)
        events = [call.args[0] for call in writer.send_control.call_args_list]
        ack = next(i for i, event in enumerate(events) if event["type"] == "session.duration.saved")
        self.assertEqual(events[ack]["database_session_id"], old_id)
        self.assertTrue(events[ack]["final"])
        self.assertEqual(events[-1]["type"], "session.ready")
        self.assertEqual(events[-1]["duration_seconds"], 0)
        self.assertNotEqual(session.database_session_id, old_id)

    async def test_final_stop_commits_the_reported_total_before_closing(self):
        session, writer, persistence = self.make_session()
        await self.start(session)
        identity = UUID(session.database_session_id)
        await session.handle_event(self.checkpoint(session, 70, "session.stop"))
        persistence.complete.assert_awaited_once_with(identity, 70)
        self.assertTrue(session.closed)
        self.assertEqual(self.events(writer, "session.duration.saved")[0]["duration_seconds"], 70)
        writer.drain.assert_awaited()

    async def test_final_commands_require_timing_fields_without_cancelling_or_completing(self):
        session, writer, persistence = self.make_session()
        await self.start(session)
        identity = session.database_session_id
        for kind in ["session.stop", "session.reset"]:
            checkpoint = self.checkpoint(session, 70, kind)
            for field in ["session_id", "database_session_id", "protocol_version", "duration_seconds"]:
                payload = {key: value for key, value in checkpoint.items() if key != field}
                await session.handle_event(payload)
            await session.handle_event({"type": kind})
        self.assertEqual(len(self.events(writer, "session.duration.error")), 10)
        self.assertEqual(self.events(writer, "session.duration.saved"), [])
        self.assertEqual(session.database_session_id, identity)
        self.assertFalse(session.closed)
        session._turns.cancel.assert_not_awaited()
        persistence.complete.assert_not_awaited()

    async def test_commit_failure_does_not_return_saved_or_completed_total(self):
        database_session = Mock(scalar=AsyncMock(return_value=65))
        transaction = AsyncMock()
        transaction.__aenter__.return_value = database_session
        transaction.__aexit__.side_effect = SQLAlchemyError("Commit failed")
        factory = Mock()
        factory.begin.return_value = transaction
        persistence = SessionRepository(factory)
        for operation in [persistence.update_duration, persistence.complete]:
            with self.assertRaises(PersistenceError):
                await operation(uuid4(), 65)


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in PostgreSQL checks")
class PostgresActiveTimeTests(EmptySchemaTest):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.persistence = SessionRepository(self.factory)

    async def test_cumulative_writes_finalization_and_inactive_rows(self):
        identity = uuid4()
        await self.persistence.start(identity)
        self.assertEqual(await self.persistence.duration(identity), 0)
        for reported, expected in [(60, 60), (65, 65), (65, 65), (62, 65)]:
            self.assertEqual(await self.persistence.update_duration(identity, reported), expected)
        self.assertEqual(await self.persistence.complete(identity, 70), 70)
        async with self.factory() as session:
            row = await session.get(Session, identity)
            self.assertEqual(row.duration_seconds, 70)
            self.assertIsNotNone(row.ended_at)
            self.assertEqual(row.status, "completed")
        for bad_id in [identity, uuid4()]:
            with self.assertRaises(DurationError):
                await self.persistence.update_duration(bad_id, 90)
        with self.assertRaises(DurationError):
            await self.persistence.update_duration(identity, True)

    async def test_independent_concurrent_retry_transactions_remain_monotonic(self):
        identity = uuid4()
        await self.persistence.start(identity)
        # Independent connections must see the fixture. Only this random schema
        # is committed, and it is removed in finally; no application rows change.
        await self.transaction.commit()
        self.transaction = await self.connection.begin()
        isolated = create_async_engine(
            database_url,
            connect_args={
                "server_settings": {"search_path": self.schema},
                "command_timeout": 10,
            },
        )
        try:
            persistence = SessionRepository(async_sessionmaker(isolated, expire_on_commit=False))
            results = await asyncio.gather(
                *(persistence.update_duration(identity, total) for total in [60, 65, 62, 65, 61, 70, 68])
            )
            self.assertTrue(all(60 <= total <= 70 for total in results))
            self.assertEqual(await persistence.duration(identity), 70)
            self.assertEqual(await persistence.complete(identity, 68), 70)
        finally:
            await isolated.dispose()
            await self.connection.execute(text(f'DROP SCHEMA "{self.schema}" CASCADE'))
            await self.transaction.commit()
            self.transaction = await self.connection.begin()
