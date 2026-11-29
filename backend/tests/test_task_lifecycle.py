"""Application resources remain available until owned background work stops."""

import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from support.providers import voice_providers

from app.domain.ai_settings import AiPreferences
from app.lib.tasks import TaskSupervisor
from app.main import create_app
from app.services.performance_tracker import PerformanceTracker
from app.services.voice.registry import SessionRegistry


class TaskLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_shutdown_drains_completed_work_and_rejects_new_work(self):
        owner = TaskSupervisor()
        finished = asyncio.Event()

        async def complete():
            await asyncio.sleep(0)
            finished.set()

        task = owner.start(complete())
        await owner.close()
        self.assertTrue(task.done())
        self.assertTrue(finished.is_set())
        with self.assertRaisesRegex(RuntimeError, "shutting down"):
            owner.start(asyncio.sleep(0))

    async def test_shutdown_cancels_and_joins_unfinished_work(self):
        owner = TaskSupervisor()
        entered, stopped = asyncio.Event(), asyncio.Event()

        async def waiting():
            try:
                entered.set()
                await asyncio.Event().wait()
            finally:
                stopped.set()

        task = owner.start(waiting())
        await entered.wait()
        await owner.close(grace_seconds=0)
        self.assertTrue(task.cancelled())
        self.assertTrue(stopped.is_set())

    async def test_lifespan_stops_evaluation_before_closing_clients_and_database(self):
        registry = SessionRegistry()
        entered, stopped = asyncio.Event(), asyncio.Event()

        async def blocked_read(*args):
            try:
                entered.set()
                await asyncio.Event().wait()
            finally:
                stopped.set()

        async def close_runtime():
            self.assertTrue(stopped.is_set())

        runtime = Mock(start=AsyncMock(), close=AsyncMock(side_effect=close_runtime))
        runtime.dependencies.return_value = voice_providers()
        persistence = Mock(performance_state=AsyncMock(side_effect=blocked_read))
        tracker = PerformanceTracker(
            tasks=registry.tasks,
            persistence=persistence,
            evaluator=Mock(),
            send=AsyncMock(),
            send_failed=AsyncMock(),
            is_open=lambda: False,
            every=1,
        )
        tracker.restore(uuid4(), 0)
        close_tasks = registry.tasks.close

        async def immediate_shutdown():
            await close_tasks(grace_seconds=0)

        database = Mock(dispose=AsyncMock())
        with (
            patch("app.bootstrap.VoiceProviderRuntime", return_value=runtime),
            patch(
                "app.bootstrap.AiSettingsRepository.load",
                new_callable=AsyncMock,
                return_value=AiPreferences(),
            ),
            patch("app.bootstrap.SessionRegistry", return_value=registry),
            patch("app.bootstrap.SettingsService.load", new_callable=AsyncMock),
            patch("app.bootstrap.ProgressReportService.recover", new_callable=AsyncMock),
            patch("app.bootstrap.backfill_embeddings", new_callable=AsyncMock),
            patch("app.bootstrap.app_logger.configure"),
            patch("app.bootstrap.engine", database),
            patch.object(registry.tasks, "close", side_effect=immediate_shutdown),
        ):
            app = create_app()
            async with app.router.lifespan_context(app):
                tracker.on_learner_message()
                await asyncio.wait_for(entered.wait(), 1)
        self.assertTrue(tracker.task.cancelled())
        runtime.close.assert_awaited_once()
        database.dispose.assert_awaited_once()

    async def test_one_session_cleanup_failure_does_not_skip_other_sessions(self):
        registry = SessionRegistry()
        sessions = [Mock(session_id=str(uuid4()), closed=False) for _ in range(2)]
        for session in sessions:
            session.request_close = AsyncMock()
            session.on_disconnect = AsyncMock()
            registry.register(session)
        sessions[0].on_disconnect.side_effect = RuntimeError("provider cleanup failed")
        with self.assertRaises(ExceptionGroup):
            await registry.close()
        for session in sessions:
            session.request_close.assert_awaited_once()
            session.on_disconnect.assert_awaited_once()
        with self.assertRaisesRegex(RuntimeError, "shutting down"):
            registry.register(Mock())

    async def test_capture_cleanup_failure_still_cancels_reply_and_releases_speech(self):
        from app.controllers.voice_session import VoiceSession

        session = VoiceSession(
            session_id=str(uuid4()),
            writer=Mock(),
            deps=voice_providers(),
            close_socket=AsyncMock(),
            registry=SessionRegistry(),
            persistence=None,
            vocabulary=None,
            memory=None,
        )
        session._capture_service.close = AsyncMock(side_effect=RuntimeError("capture cleanup failed"))
        session._turns.cancel = AsyncMock()
        session._turns.drop_tts = AsyncMock()
        with self.assertRaisesRegex(RuntimeError, "capture cleanup failed"):
            await session.on_disconnect()
        session._turns.cancel.assert_awaited_once_with("disconnect")
        session._turns.drop_tts.assert_awaited_once()
