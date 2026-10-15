"""Learner memory storage: personal facts and recurring mistake groups.

`save_personal_memories` and `record_mistakes` write inside a transaction the
caller already owns, so memory is saved atomically with the performance
snapshot or the tutor message it came from. `MemoryRepository` runs its own
short transactions for reads, edits and deletes.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Literal
from uuid import UUID, uuid4

from asyncpg import PostgresError
from sqlalchemy import case, delete, func, literal_column, or_, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contracts.memory import (
    MemoryNotFound,
    MemoryStorageError,
    MistakePatternRecord,
    PersonalMemoryChanges,
    PersonalMemoryRecord,
)
from app.domain.memory import MemoryCategory, MemoryKind, MemoryStatus, PersonalMemoryDraft
from app.domain.mistakes import MAX_RECENT_EXAMPLES, MistakeObservation
from app.domain.performance import Category
from app.lib.logger import app_logger
from app.models import MistakePattern, PersonalMemory

MistakeSort = Literal["frequent", "recent"]
# Built from an integer constant, never from input.
_KEEP_RECENT = literal_column(f"'$[0 to {MAX_RECENT_EXAMPLES - 1}]'::jsonpath")
_MISTAKE_ORDER = {
    "frequent": (MistakePattern.occurrence_count.desc(), MistakePattern.last_seen_at.desc()),
    "recent": (MistakePattern.last_seen_at.desc(), MistakePattern.occurrence_count.desc()),
}


async def save_personal_memories(session: AsyncSession, memories: Sequence[PersonalMemoryDraft]) -> None:
    """Insert new memories or refresh existing keys. Manually edited rows are left unchanged."""
    for memory in memories:
        statement = insert(PersonalMemory).values(
            id=uuid4(),
            kind=memory.kind,
            category=memory.category,
            memory_key=memory.memory_key,
            label=memory.label,
            value=memory.value,
            evidence=memory.evidence,
            event_date=memory.event_date,
        )
        new = statement.excluded
        changed = or_(
            PersonalMemory.value.is_distinct_from(new.value),
            PersonalMemory.label.is_distinct_from(new.label),
            PersonalMemory.event_date.is_distinct_from(new.event_date),
        )
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=[PersonalMemory.memory_key],
                set_={
                    "kind": new.kind,
                    "category": new.category,
                    "label": new.label,
                    "value": new.value,
                    "evidence": new.evidence,
                    "event_date": new.event_date,
                    # Updated means the fact changed; confirmed means it was said again.
                    "updated_at": case((changed, func.now()), else_=PersonalMemory.updated_at),
                    "last_confirmed_at": func.now(),
                },
                where=PersonalMemory.manually_edited.is_(False),
            )
        )


async def record_mistakes(
    session: AsyncSession, observations: Sequence[MistakeObservation], seen_at: datetime
) -> None:
    """Count each observation once in its group and keep it as the newest example."""
    for observation in observations:
        pattern = observation.pattern
        statement = insert(MistakePattern).values(
            id=uuid4(),
            category=pattern.category,
            pattern_key=observation.pattern_key,
            label=pattern.label,
            occurrence_count=1,
            recent_examples=[observation.example(seen_at.isoformat())],
            first_seen_at=seen_at,
            last_seen_at=seen_at,
        )
        new = statement.excluded
        newest_first = new.recent_examples.op("||", return_type=JSONB)(MistakePattern.recent_examples)
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=[MistakePattern.category, MistakePattern.pattern_key],
                set_={
                    "label": new.label,
                    "occurrence_count": MistakePattern.occurrence_count + 1,
                    "recent_examples": func.jsonb_path_query_array(newest_first, _KEEP_RECENT),
                    "last_seen_at": func.greatest(MistakePattern.last_seen_at, new.last_seen_at),
                    "updated_at": func.now(),
                },
            )
        )


def _personal_record(row: PersonalMemory) -> PersonalMemoryRecord:
    return {
        "id": row.id,
        "kind": row.kind,
        "category": row.category,
        "memory_key": row.memory_key,
        "label": row.label,
        "value": row.value,
        "evidence": row.evidence,
        "status": row.status,
        "event_date": row.event_date,
        "manually_edited": row.manually_edited,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "last_confirmed_at": row.last_confirmed_at,
    }


def _mistake_record(row: MistakePattern) -> MistakePatternRecord:
    return {
        "id": row.id,
        "category": row.category,
        "pattern_key": row.pattern_key,
        "label": row.label,
        "occurrence_count": row.occurrence_count,
        "recent_examples": list(row.recent_examples),
        "first_seen_at": row.first_seen_at,
        "last_seen_at": row.last_seen_at,
    }


class MemoryRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def _transaction(self, operation: str) -> AsyncIterator[AsyncSession]:
        try:
            async with self._session_factory.begin() as session:
                yield session
        except MemoryStorageError:
            raise
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.memory.failed", exception=error, operation=operation)
            raise MemoryStorageError(
                "Your learning memory is unavailable right now. Please try again."
            ) from None

    async def list_personal(
        self,
        *,
        kind: MemoryKind | None = None,
        category: MemoryCategory | None = None,
        status: MemoryStatus | None = None,
        offset: int = 0,
        limit: int = 25,
    ) -> tuple[list[PersonalMemoryRecord], int]:
        filters = [
            column == value
            for column, value in (
                (PersonalMemory.kind, kind),
                (PersonalMemory.category, category),
                (PersonalMemory.status, status),
            )
            if value is not None
        ]
        async with self._transaction("list_personal") as session:
            total = await session.scalar(select(func.count(PersonalMemory.id)).where(*filters))
            rows = await session.scalars(
                select(PersonalMemory)
                .where(*filters)
                .order_by(PersonalMemory.last_confirmed_at.desc(), PersonalMemory.id)
                .offset(offset)
                .limit(limit)
            )
            return [_personal_record(row) for row in rows], total or 0

    async def update_personal(self, memory_id: UUID, changes: PersonalMemoryChanges) -> PersonalMemoryRecord:
        """Apply a manual edit; later automatic extraction will not overwrite it."""
        async with self._transaction("update_personal") as session:
            row = await session.scalar(
                update(PersonalMemory)
                .where(PersonalMemory.id == memory_id)
                .values(**changes, manually_edited=True, updated_at=func.now())
                .returning(PersonalMemory)
            )
            if row is None:
                raise MemoryNotFound("This memory no longer exists.")
            return _personal_record(row)

    async def delete_personal(self, memory_id: UUID) -> None:
        async with self._transaction("delete_personal") as session:
            deleted = await session.scalar(
                delete(PersonalMemory).where(PersonalMemory.id == memory_id).returning(PersonalMemory.id)
            )
            if deleted is None:
                raise MemoryNotFound("This memory no longer exists.")

    async def list_mistakes(
        self,
        *,
        category: Category | None = None,
        sort: MistakeSort = "frequent",
        offset: int = 0,
        limit: int = 25,
    ) -> tuple[list[MistakePatternRecord], int]:
        filters = [MistakePattern.category == category] if category is not None else []
        async with self._transaction("list_mistakes") as session:
            total = await session.scalar(select(func.count(MistakePattern.id)).where(*filters))
            rows = await session.scalars(
                select(MistakePattern)
                .where(*filters)
                .order_by(*_MISTAKE_ORDER[sort], MistakePattern.id)
                .offset(offset)
                .limit(limit)
            )
            return [_mistake_record(row) for row in rows], total or 0

    async def delete_mistake(self, pattern_id: UUID) -> None:
        async with self._transaction("delete_mistake") as session:
            deleted = await session.scalar(
                delete(MistakePattern).where(MistakePattern.id == pattern_id).returning(MistakePattern.id)
            )
            if deleted is None:
                raise MemoryNotFound("This mistake group no longer exists.")

    async def tutor_memory(
        self, *, today: date, personal_limit: int, mistakes_since: datetime, mistake_limit: int
    ) -> tuple[list[PersonalMemoryRecord], list[MistakePatternRecord]]:
        """Active memories (no past events) and the most frequent recent mistake groups."""
        async with self._transaction("tutor_memory") as session:
            personal = await session.scalars(
                select(PersonalMemory)
                .where(
                    PersonalMemory.status == "active",
                    or_(PersonalMemory.event_date.is_(None), PersonalMemory.event_date >= today),
                )
                .order_by(PersonalMemory.last_confirmed_at.desc())
                .limit(personal_limit)
            )
            personal_records = [_personal_record(row) for row in personal]
            mistakes = await session.scalars(
                select(MistakePattern)
                .where(MistakePattern.last_seen_at >= mistakes_since)
                .order_by(*_MISTAKE_ORDER["frequent"])
                .limit(mistake_limit)
            )
            return personal_records, [_mistake_record(row) for row in mistakes]
