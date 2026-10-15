"""Active socket registry and bounded, one-time conversation resume snapshots."""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from contextlib import asynccontextmanager

from app import settings
from app.contracts.voice import RegisteredSession
from app.lib.logger import app_logger
from app.lib.tasks import TaskSupervisor
from app.services.voice.conversation import ConversationResumeStore


class SessionRegistry:
    """Tracks active WebSocket sessions; resume snapshots live in ConversationResumeStore."""

    def __init__(self, *, resume_limit: int = 64) -> None:
        self.tasks = TaskSupervisor()
        self._closing = False
        self._sessions: OrderedDict[str, RegisteredSession] = OrderedDict()
        # Shared by claim, release and writes: ownership cannot change mid-commit.
        self._timing_lock = asyncio.Lock()
        self._timing_writers: dict[str, RegisteredSession] = {}
        self.conversations = ConversationResumeStore(
            limit=resume_limit, ttl_seconds=settings.VOICE_SESSION_IDLE_TIMEOUT_SECONDS
        )

    def register(self, session: RegisteredSession) -> None:
        if self._closing:
            raise RuntimeError("Voice session registry is shutting down.")
        self._prune()
        self._sessions[session.session_id] = session
        while len(self._sessions) > settings.VOICE_MAX_SESSIONS:
            _, oldest = self._sessions.popitem(last=False)
            if not oldest.closed:
                app_logger.event(
                    "session.evicted",
                    session_id=oldest.session_id,
                    level=logging.WARNING,
                )
                self.tasks.start(oldest.request_close())

    def live_for_database(self, database_session_id: str) -> RegisteredSession | None:
        """Newest started, open socket for a stored conversation (after a reconnect)."""
        for session in reversed(self._sessions.values()):
            if session.started and not session.closed and session.database_session_id == database_session_id:
                return session
        return None

    async def claim_timing(self, session: RegisteredSession) -> bool:
        async with self._timing_lock:
            owner = self._timing_writers.get(session.database_session_id)
            if owner is not None and owner is not session and not owner.closed:
                return False
            self._timing_writers[session.database_session_id] = session
            return True

    async def release_timing(self, session: RegisteredSession) -> None:
        async with self._timing_lock:
            if self._timing_writers.get(session.database_session_id) is session:
                del self._timing_writers[session.database_session_id]

    @asynccontextmanager
    async def timing_writer(self, session: RegisteredSession):
        async with self._timing_lock:
            yield (not session.closed and self._timing_writers.get(session.database_session_id) is session)

    def drop_session(self, session: RegisteredSession) -> None:
        self._sessions.pop(session.session_id, None)

    def forget(self, session: RegisteredSession) -> None:
        self._sessions.pop(session.session_id, None)
        self.conversations.discard(session.resume_token)

    def _prune(self) -> None:
        for session_id, session in list(self._sessions.items()):
            if session.closed:
                self._sessions.pop(session_id, None)

    async def _close_session(self, session: RegisteredSession) -> None:
        try:
            await session.request_close()
        finally:
            await session.on_disconnect()

    async def close(self) -> None:
        """Stop every session and evaluation before their dependencies close."""
        self._closing = True
        sessions = list(self._sessions.values())
        try:
            results = await asyncio.gather(
                *(self._close_session(session) for session in sessions), return_exceptions=True
            )
        finally:
            self._sessions.clear()
            self._timing_writers.clear()
            await self.tasks.close()
        failures = [result for result in results if isinstance(result, Exception)]
        if failures:
            raise ExceptionGroup("Voice sessions failed during shutdown.", failures)
