"""Read-only aggregates for the dashboard: practice sessions and vocabulary counts."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

from asyncpg import PostgresError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contracts.dashboard import DashboardStorageError, SessionActivity, VocabularyCounts
from app.lib.logger import app_logger
from app.models import LessonAttempt, Message, Session, VocabularyItem


class DashboardRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def _transaction(self, operation: str) -> AsyncIterator[AsyncSession]:
        try:
            async with self._session_factory.begin() as session:
                yield session
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.dashboard.failed", exception=error, operation=operation)
            raise DashboardStorageError(
                "Your dashboard is unavailable right now. Please try again."
            ) from None

    async def sessions_since(self, since: datetime) -> list[SessionActivity]:
        """Sessions started at or after `since`, newest first, with their lesson attempt if any."""
        message_count = (
            select(func.count(Message.id)).where(Message.session_id == Session.id).scalar_subquery()
        )
        statement = (
            select(
                Session.id,
                Session.title,
                Session.started_at,
                Session.duration_seconds,
                message_count.label("message_count"),
                LessonAttempt.kind.label("attempt_kind"),
                LessonAttempt.lesson_id,
            )
            .outerjoin(LessonAttempt, LessonAttempt.session_id == Session.id)
            .where(Session.started_at >= since)
            .order_by(Session.started_at.desc())
        )
        async with self._transaction("sessions_since") as session:
            rows = (await session.execute(statement)).mappings()
            return [
                {
                    "id": row["id"],
                    "title": row["title"],
                    "started_at": row["started_at"],
                    "duration_seconds": row["duration_seconds"],
                    "message_count": row["message_count"] or 0,
                    "attempt_kind": row["attempt_kind"],
                    "lesson_id": row["lesson_id"],
                }
                for row in rows
            ]

    async def vocabulary_counts(
        self, *, month_start: datetime, previous_month_start: datetime
    ) -> VocabularyCounts:
        current = VocabularyItem.archived_at.is_(None)
        statement = select(
            func.count().filter(current),
            func.count().filter(current, VocabularyItem.is_active.is_(True)),
            func.count().filter(VocabularyItem.created_at >= month_start),
            func.count().filter(
                VocabularyItem.created_at >= previous_month_start, VocabularyItem.created_at < month_start
            ),
        ).select_from(VocabularyItem)
        async with self._transaction("vocabulary_counts") as session:
            total, practising, this_month, last_month = (await session.execute(statement)).one()
            return {
                "total": total,
                "practising": practising,
                "added_this_month": this_month,
                "added_last_month": last_month,
            }
