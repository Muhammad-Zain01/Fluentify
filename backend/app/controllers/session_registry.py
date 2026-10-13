"""Active socket registry and bounded, one-time conversation resume snapshots."""
from __future__ import annotations
import asyncio
import logging
from collections import OrderedDict
from typing import TYPE_CHECKING
from app import settings
from app.observability import log_event
from app.services.conversation_store import ConversationResumeStore
if TYPE_CHECKING:
    from app.controllers.voice_session import VoiceSession

class SessionRegistry:
    """Tracks active WebSocket sessions; resume snapshots live in ConversationResumeStore."""

    def __init__(self, *, resume_limit: int = 64) -> None:
        self._sessions: OrderedDict[str, VoiceSession] = OrderedDict()
        self.conversations = ConversationResumeStore(
            limit=resume_limit, ttl_seconds=settings.VOICE_SESSION_IDLE_TIMEOUT_SECONDS
        )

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

    def live_for_database(self, database_session_id: str) -> VoiceSession | None:
        """Newest started, open socket for a stored conversation (after a reconnect)."""
        for session in reversed(self._sessions.values()):
            if session.started and not session.closed and session.database_session_id == database_session_id:
                return session
        return None

    def drop_session(self, session: VoiceSession) -> None:
        self._sessions.pop(session.session_id, None)

    def forget(self, session: VoiceSession) -> None:
        self._sessions.pop(session.session_id, None)
        self.conversations.discard(session.resume_token)

    def _prune(self) -> None:
        for session_id, session in list(self._sessions.items()):
            if session.closed:
                self._sessions.pop(session_id, None)


SESSIONS = SessionRegistry()
