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
from sqlalchemy import and_, case, delete, func, literal_column, null, or_, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contracts.memory import (
    MemoryNotFound,
    MemoryStorageError,
    MistakeExample,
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
# Facts in these areas describe who the learner is, so every reply knows them without a search.
CORE_CATEGORIES = ("work", "education", "family_people", "location")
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
                    # A changed fact means something else, so its vector is written again.
                    "embedding": case((changed, null()), else_=PersonalMemory.embedding),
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
                .values(
                    **changes,
                    manually_edited=True,
                    updated_at=func.now(),
                    **({"embedding": None} if {"label", "value"} & changes.keys() else {}),
                )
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

    async def tutor_core(
        self,
        *,
        today: date,
        events_until: date,
        core_limit: int,
        mistakes_since: datetime,
        mistake_limit: int,
    ) -> tuple[list[PersonalMemoryRecord], list[MistakePatternRecord]]:
        """What every reply should know without searching, and the most frequent recent mistakes.

        Core memories are the learner's preferences, their basic facts (work, studies, family,
        where they live) and events coming up soon. Everything else is recalled by meaning.
        """
        async with self._transaction("tutor_core") as session:
            personal = await session.scalars(
                select(PersonalMemory)
                .where(
                    PersonalMemory.status == "active",
                    or_(
                        PersonalMemory.kind == "preference",
                        and_(
                            PersonalMemory.kind == "fact",
                            PersonalMemory.category.in_(CORE_CATEGORIES),
                        ),
                        and_(
                            PersonalMemory.kind == "event",
                            PersonalMemory.event_date >= today,
                            PersonalMemory.event_date <= events_until,
                        ),
                    ),
                )
                .order_by(PersonalMemory.last_confirmed_at.desc())
                .limit(core_limit)
            )
            personal_records = [_personal_record(row) for row in personal]
            mistakes = await session.scalars(
                select(MistakePattern)
                .where(MistakePattern.last_seen_at >= mistakes_since)
                .order_by(*_MISTAKE_ORDER["frequent"])
                .limit(mistake_limit)
            )
            return personal_records, [_mistake_record(row) for row in mistakes]

    async def mistake_examples(self, patterns: Sequence[str], limit: int) -> list[MistakeExample]:
        """The learner's newest examples of these mistake patterns, for a lesson on them."""
        if not patterns:
            return []
        async with self._transaction("mistake_examples") as session:
            rows = await session.scalars(
                select(MistakePattern)
                .where(MistakePattern.pattern_key.in_(list(patterns)))
                .order_by(MistakePattern.last_seen_at.desc())
            )
            examples = [example for row in rows for example in row.recent_examples]
            return examples[:limit]

    async def memories_needing_embeddings(self, model: str, limit: int) -> list[PersonalMemoryRecord]:
        async with self._transaction("memories_needing_embeddings") as session:
            rows = await session.scalars(
                select(PersonalMemory)
                .where(
                    or_(
                        PersonalMemory.embedding.is_(None),
                        PersonalMemory.embedding_model.is_distinct_from(model),
                    )
                )
                .order_by(PersonalMemory.id)
                .limit(limit)
            )
            return [_personal_record(row) for row in rows]

    async def save_memory_embeddings(self, vectors: dict[UUID, list[float]], model: str) -> None:
        """Store vectors without touching `updated_at`: embedding is not an edit."""
        async with self._transaction("save_memory_embeddings") as session:
            for memory_id, vector in vectors.items():
                await session.execute(
                    update(PersonalMemory)
                    .where(PersonalMemory.id == memory_id)
                    .values(embedding=vector, embedding_model=model)
                )

    async def recall(
        self, vector: list[float], *, model: str, today: date, limit: int, max_distance: float
    ) -> list[PersonalMemoryRecord]:
        """Active memories closest in meaning to `vector`, nearest first, within `max_distance`."""
        distance = PersonalMemory.embedding.cosine_distance(vector)
        async with self._transaction("recall") as session:
            rows = await session.scalars(
                select(PersonalMemory)
                .where(
                    PersonalMemory.status == "active",
                    PersonalMemory.embedding.is_not(None),
                    PersonalMemory.embedding_model == model,
                    or_(PersonalMemory.event_date.is_(None), PersonalMemory.event_date >= today),
                    distance <= max_distance,
                )
                .order_by(distance)
                .limit(limit)
            )
            return [_personal_record(row) for row in rows]
