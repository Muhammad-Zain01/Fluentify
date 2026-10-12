"""Short transactions for the existing voice conversation lifecycle."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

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

    async def start(self, session_id: UUID) -> None:
        async with self._transaction(session_id, "start") as session:
            await self._ensure_session(session, session_id)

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
