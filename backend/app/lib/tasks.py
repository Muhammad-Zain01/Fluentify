"""Explicit ownership and bounded shutdown of application background tasks."""

import asyncio
from collections.abc import Coroutine
from typing import Any

from app.lib.logger import app_logger


class SingleTaskOwner:
    """For a service that runs at most one background task at a time, held in `_task`."""

    _task: asyncio.Task | None = None

    @property
    def task(self) -> asyncio.Task | None:
        return self._task

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def cancel(self) -> None:
        if self.running:
            self._task.cancel()
        self._task = None


class TaskSupervisor:
    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[None]] = set()
        self._closing = False

    def start(self, operation: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        if self._closing:
            operation.close()
            raise RuntimeError("Background task owner is shutting down.")
        task = asyncio.create_task(operation)
        self._tasks.add(task)
        task.add_done_callback(self._finished)
        return task

    def _finished(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and (error := task.exception()) is not None:
            app_logger.error("background.task.failed", exception=error)

    def contains(self, task: asyncio.Task[None]) -> bool:
        return task in self._tasks

    async def close(self, *, grace_seconds: float = 5, cancel_seconds: float = 2) -> None:
        self._closing = True
        if not self._tasks:
            return
        pending = set(self._tasks)
        try:
            _, pending = await asyncio.wait(pending, timeout=grace_seconds)
        finally:
            for task in pending:
                task.cancel()
            if pending:
                _, pending = await asyncio.wait(pending, timeout=cancel_seconds)
            if pending:
                raise RuntimeError("Background tasks did not stop before the shutdown deadline.")
