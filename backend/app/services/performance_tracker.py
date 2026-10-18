"""Schedule background performance evaluations for one voice session.

Every Nth learner message starts a plain asyncio task. It assesses the learner
messages after the stored checkpoint (`evaluated_through`) in batches of N, one
batch at a time, so no message is skipped or assessed twice. The conversation
never waits for it; failures keep the previous snapshot, are logged, and retry
on the next learner message.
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
from app.domain.performance import SessionPerformance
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
        on_saved: Callable[[], None] | None = None,
        every: int | None = None,
        window: int | None = None,
    ) -> None:
        self._tasks = tasks
        self._persistence = persistence
        self._evaluator = evaluator
        self._send = send
        self._send_failed = send_failed
        self._is_open = is_open
        self._on_saved = on_saved
        self._every = every or settings.PERFORMANCE_EVERY_LEARNER_MESSAGES
        # Most messages one evaluation request reads: the batch plus earlier context.
        self._window = window or settings.PERFORMANCE_WINDOW
        self._session_id: UUID | None = None
        self._pending = 0
        self._task: asyncio.Task | None = None
        # Last step reached by the running evaluation, for failure logs.
        self._stage = "load"
        # Lesson answers are practice sentences, not facts about the learner, so a lesson
        # session keeps its scores but saves no personal memories.
        self.collect_memories = True

    @property
    def task(self) -> asyncio.Task | None:
        return self._task

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def restore(self, session_id: UUID, pending_learner_messages: int) -> None:
        """Bind to the database session; a full pending batch is assessed right away."""
        self._session_id = session_id
        self._pending = max(0, pending_learner_messages)
        if self._pending >= self._every and not self.running:
            self._start()

    def on_learner_message(self) -> None:
        if self._session_id is None:
            return
        self._pending += 1
        if self._pending >= self._every and not self.running:
            self._start()

    def cancel(self) -> None:
        if self.running:
            self._task.cancel()
        self._task = None

    def _start(self) -> None:
        self._pending = 0
        self._task = self._tasks.start(self._run(self._session_id))

    async def _run(self, session_id: UUID) -> None:
        """Assess full batches until fewer than N learner messages are waiting."""
        first = True
        try:
            while True:
                self._stage = "load"
                stored, pending = await self._persistence.performance_state(session_id)
                # The trigger already counted a full batch; later rounds check storage.
                if not first and pending < self._every:
                    self._pending = max(self._pending, pending)
                    return
                first = False
                if not await self._assess_next_batch(session_id, stored):
                    return
        except asyncio.CancelledError:
            raise
        except (LlmJsonError, EvaluationError, PersistenceError) as error:
            app_logger.event(
                "performance.failed",
                level=logging.WARNING,
                session_id=str(session_id),
                stage=self._stage,
                error=type(error).__name__,
                detail=str(error)[:300],
            )
            await self._after_failure()
        except Exception as error:
            app_logger.error(
                "performance.failed", exception=error, session_id=str(session_id), stage=self._stage
            )
            await self._after_failure()

    async def _assess_next_batch(self, session_id: UUID, stored: SessionPerformance | None) -> bool:
        """Evaluate and save one batch. False means there is nothing more to do now."""
        previous = stored.current if stored else None
        batch = await self._persistence.evaluation_batch(
            session_id,
            after=previous.evaluated_through if previous else 0,
            learner_limit=self._every,
            window=self._window,
        )
        if not any(message.assessed and message.role == "user" for message in batch):
            return False
        self._stage = "evaluate"
        evaluation = await self._evaluator.evaluate(batch, previous)
        self._stage = "save"
        memories = evaluation.memories if self.collect_memories else []
        saved = await self._persistence.save_performance(session_id, evaluation.snapshot, memories)
        if saved is None:
            app_logger.event("performance.stale", session_id=str(session_id))
            return False
        snapshot = evaluation.snapshot
        app_logger.event(
            "performance.updated",
            session_id=str(session_id),
            evaluated_through=snapshot.evaluated_through,
            mistakes=len(snapshot.mistakes),
            memories=len(memories),
            **snapshot.scores.model_dump(),
        )
        if self._on_saved is not None:
            self._on_saved()
        if self._is_open():
            self._stage = "send"
            await self._send(saved.to_json())
        return True

    async def _after_failure(self) -> None:
        # The checkpoint did not move, so the next learner message retries the batch.
        self._pending = max(self._pending, self._every - 1)
        await self._notify_failed()

    async def _notify_failed(self) -> None:
        """Let the client leave its scoring state; the stored snapshot is unchanged."""
        if not self._is_open():
            return
        try:
            await self._send_failed()
        except Exception as error:
            app_logger.error("performance.failed_notice", exception=error)
