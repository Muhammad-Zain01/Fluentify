"""Schedule background performance evaluations for one voice session.

Counts learner messages and, on every Nth one, evaluates the latest window in a
plain asyncio task. The conversation never waits for it; failures keep the
previous snapshot and are only logged.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from app import settings
from app.contracts.llm import LlmJsonError
from app.contracts.persistence import PersistenceError
from app.lib.logger import app_logger
from app.lib.tasks import TaskSupervisor
from app.repositories.sessions import SessionRepository
from app.services.performance_evaluator import EvaluationError, PerformanceEvaluator

SendPerformance = Callable[[dict[str, Any]], Awaitable[None]]
SendFailure = Callable[[], Awaitable[None]]


class PerformanceTracker:
    def __init__(
        self,
        *,
        tasks: TaskSupervisor,
        persistence: SessionRepository,
        evaluator: PerformanceEvaluator,
        send: SendPerformance,
        send_failed: SendFailure,
        is_open: Callable[[], bool],
        every: int | None = None,
        window: int | None = None,
    ) -> None:
        self._tasks = tasks
        self._persistence = persistence
        self._evaluator = evaluator
        self._send = send
        self._send_failed = send_failed
        self._is_open = is_open
        self._every = every or settings.PERFORMANCE_EVERY_LEARNER_MESSAGES
        self._window = window or settings.PERFORMANCE_WINDOW
        self._session_id: UUID | None = None
        self._pending = 0
        self._task: asyncio.Task | None = None

    @property
    def task(self) -> asyncio.Task | None:
        return self._task

    def restore(self, session_id: UUID, pending_learner_messages: int) -> None:
        """Bind to the database session and resume the cadence after a reconnect."""
        self._session_id = session_id
        self._pending = max(0, pending_learner_messages)

    def on_learner_message(self) -> None:
        if self._session_id is None:
            return
        self._pending += 1
        if self._pending < self._every:
            return
        self._pending = 0
        self.cancel()
        task = self._tasks.start(self._evaluate(self._session_id))
        self._task = task

    def cancel(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()
        self._task = None

    async def _evaluate(self, session_id: UUID) -> None:
        stage = "load"
        try:
            window = await self._persistence.recent_messages(session_id, self._window)
            stored, _ = await self._persistence.performance_state(session_id)
            stage = "evaluate"
            snapshot = await self._evaluator.evaluate(window, stored.current if stored else None)
            stage = "save"
            saved = await self._persistence.save_performance(session_id, snapshot)
            if saved is None:
                app_logger.event("performance.stale", session_id=str(session_id))
                return
            app_logger.event(
                "performance.updated",
                session_id=str(session_id),
                evaluated_through=snapshot.evaluated_through,
                mistakes=len(snapshot.mistakes),
                **snapshot.scores.model_dump(),
            )
            if self._is_open():
                stage = "send"
                await self._send(saved.to_json())
        except asyncio.CancelledError:
            raise
        except (LlmJsonError, EvaluationError, PersistenceError) as error:
            app_logger.event(
                "performance.failed",
                level=logging.WARNING,
                session_id=str(session_id),
                stage=stage,
                error=type(error).__name__,
                detail=str(error)[:300],
            )
            await self._notify_failed()
        except Exception as error:
            app_logger.error("performance.failed", exception=error, session_id=str(session_id), stage=stage)
            await self._notify_failed()

    async def _notify_failed(self) -> None:
        """Let the client leave its scoring state; the stored snapshot is unchanged."""
        if not self._is_open():
            return
        try:
            await self._send_failed()
        except Exception as error:
            app_logger.error("performance.failed_notice", exception=error)
