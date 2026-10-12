"""Short transactions for the existing voice conversation lifecycle."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from asyncpg import PostgresError
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.lib.logger import app_logger
from app.models import Message, Session


class PersistenceError(RuntimeError):
    """Safe client-facing failure without SQL, content, or connection details."""


class SessionPersistence:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def _transaction(self, session_id: UUID, operation: str) -> AsyncIterator[AsyncSession]:
        try:
            async with self._session_factory.begin() as session:
                yield session
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.persistence.failed", exception=error,
                             session_id=str(session_id), operation=operation)
            raise PersistenceError("The conversation could not be saved. Please try again.") from None

    async def _ensure_session(self, session: AsyncSession, session_id: UUID) -> None:
        await session.execute(insert(Session).values(id=session_id).on_conflict_do_nothing(
            index_elements=[Session.id]))

    async def create_session(self, title: str | None = None) -> dict:
        """Create a durable session before the client opens its voice socket."""
        session_id = uuid4()
        try:
            async with self._session_factory.begin() as session:
                conversation = Session(id=session_id, title=title)
                session.add(conversation)
                await session.flush()
                await session.refresh(conversation)
                return self._session_record(conversation, message_count=0)
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.persistence.failed", exception=error,
                             session_id=str(session_id), operation="create_session")
            raise PersistenceError("The conversation could not be created. Please try again.") from None

    async def list_sessions(self, limit: int = 50) -> list[dict]:
        """Return recent sessions and message counts for the session picker."""
        message_count = select(func.count(Message.id)).where(
            Message.session_id == Session.id
        ).scalar_subquery().label("message_count")
        statement = select(
            Session.id, Session.title, Session.status, Session.created_at,
            Session.started_at, Session.ended_at, Session.duration_seconds,
            message_count,
        ).order_by(Session.created_at.desc()).limit(limit)
        try:
            async with self._session_factory() as session:
                rows = (await session.execute(statement)).mappings().all()
                return [dict(row) for row in rows]
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.persistence.failed", exception=error,
                             operation="list_sessions")
            raise PersistenceError("The conversations could not be loaded. Please try again.") from None

    @staticmethod
    def _session_record(conversation: Session, *, message_count: int) -> dict:
        return {
            "id": conversation.id,
            "title": conversation.title,
            "status": conversation.status,
            "created_at": conversation.created_at,
            "started_at": conversation.started_at,
            "ended_at": conversation.ended_at,
            "duration_seconds": conversation.duration_seconds,
            "message_count": message_count,
        }

    async def start(self, session_id: UUID, *, history_limit: int = 20) -> list[dict[str, str]]:
        """Ensure an active session and recover bounded context from PostgreSQL."""
        async with self._transaction(session_id, "start") as session:
            await self._ensure_session(session, session_id)
            conversation = await session.get(Session, session_id)
            if conversation.status != "active":
                raise PersistenceError("This conversation has already been completed. Start a new session.")
            messages = (await session.scalars(select(Message).where(
                Message.session_id == session_id
            ).order_by(Message.sequence_number.desc()).limit(history_limit))).all()
            return [{"role": message.role, "content": message.content} for message in reversed(messages)]

    async def append_message(self, session_id: UUID, role: str, content: str) -> None:
        async with self._transaction(session_id, "append_message") as session:
            await self._ensure_session(session, session_id)
            # Every writer locks the parent before allocating a sequence number.
            # This serializes concurrent writes without holding a socket-long session.
            conversation = await session.scalar(select(Session).where(
                Session.id == session_id).with_for_update())
            if conversation.status != "active":
                raise PersistenceError("This conversation has already been completed.")
            sequence = await session.scalar(select(
                func.coalesce(func.max(Message.sequence_number), 0) + 1
            ).where(Message.session_id == session_id))
            session.add(Message(session_id=session_id, sequence_number=sequence,
                                role=role, content=content))

    async def complete(self, session_id: UUID) -> None:
        async with self._transaction(session_id, "complete") as session:
            await session.execute(update(Session).where(Session.id == session_id).values(status="completed"))
