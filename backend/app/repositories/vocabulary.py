"""Vocabulary library storage: create, list, edit, activate and archive items."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID

from asyncpg import PostgresError
from sqlalchemy import RowMapping, Text, case, cast, func, or_, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contracts.vocabulary import (
    DuplicateVocabulary,
    VocabularyCandidate,
    VocabularyChanges,
    VocabularyError,
    VocabularyNotFound,
    VocabularyRecord,
)
from app.domain.vocabulary import normalize_term, renamed_synonyms
from app.lib.logger import app_logger
from app.models import VocabularyItem

EDITABLE_FIELDS = (
    "term",
    "item_type",
    "part_of_speech",
    "definition",
    "example_sentence",
    "category",
    "cefr_level",
    "synonyms",
    "is_active",
)
SORT_COLUMNS = {
    "created_at": VocabularyItem.created_at,
    "updated_at": VocabularyItem.updated_at,
    "term": VocabularyItem.normalized_term,
    "cefr_level": VocabularyItem.cefr_level,
    "category": VocabularyItem.category,
}
CEFR_ORDER = ("A1", "A2", "B1", "B2", "C1", "C2")
# Items the learner is practicing rank as if this much closer in meaning.
PRACTICING_BOOST = 0.05
ADVANCED_LEVELS = ("C1", "C2")


def _order_by(sort_by: str, order: str) -> tuple:
    """Requested column first (empty values last), then term and id so pages never shuffle."""
    column = SORT_COLUMNS[sort_by]
    primary = (column.desc() if order == "desc" else column.asc()).nulls_last()
    return primary, VocabularyItem.normalized_term.asc(), VocabularyItem.id


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class VocabularyRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def _transaction(self, operation: str) -> AsyncIterator[AsyncSession]:
        try:
            async with self._session_factory.begin() as session:
                yield session
        except VocabularyError:
            raise
        except IntegrityError as error:
            if "uq_vocabulary_items_term_type" in str(error.orig):
                raise DuplicateVocabulary("This item is already in your vocabulary.") from None
            app_logger.error("database.vocabulary.failed", exception=error, operation=operation)
            raise VocabularyError("Your vocabulary could not be saved. Please try again.") from None
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.vocabulary.failed", exception=error, operation=operation)
            raise VocabularyError("Your vocabulary is unavailable right now. Please try again.") from None

    async def create(self, fields: dict) -> VocabularyRecord:
        async with self._transaction("create") as session:
            item = VocabularyItem(**fields, normalized_term=normalize_term(fields["term"]))
            session.add(item)
            await session.flush()
            await session.refresh(item)
            return record(item)

    async def list(
        self,
        *,
        status: str | None = None,
        item_type: str | None = None,
        category: str | None = None,
        cefr_level: str | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        order: str = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[VocabularyRecord], int]:
        """One page of live items and the total number that match."""
        conditions = [VocabularyItem.archived_at.is_(None)]
        if status in ("active", "default"):
            conditions.append(VocabularyItem.is_active.is_(status == "active"))
        if item_type:
            conditions.append(VocabularyItem.item_type == item_type)
        if category:
            conditions.append(VocabularyItem.category == category)
        if cefr_level:
            conditions.append(VocabularyItem.cefr_level == cefr_level)
        if search and search.strip():
            pattern = f"%{_escape_like(normalize_term(search))}%"
            conditions.append(
                or_(
                    VocabularyItem.normalized_term.like(pattern, escape="\\"),
                    VocabularyItem.definition.ilike(pattern, escape="\\"),
                    cast(VocabularyItem.synonyms, Text).ilike(pattern, escape="\\"),
                )
            )
        async with self._transaction("list") as session:
            total = await session.scalar(select(func.count(VocabularyItem.id)).where(*conditions))
            items = (
                await session.scalars(
                    select(VocabularyItem)
                    .where(*conditions)
                    .order_by(*_order_by(sort_by, order))
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
            return [record(item) for item in items], total or 0

    async def stats(self) -> dict:
        live = VocabularyItem.archived_at.is_(None)
        week_ago = datetime.now(UTC) - timedelta(days=7)
        async with self._transaction("stats") as session:
            totals = (
                await session.execute(
                    select(
                        func.count(VocabularyItem.id),
                        func.count(VocabularyItem.id).filter(VocabularyItem.is_active.is_(True)),
                        func.count(VocabularyItem.id).filter(VocabularyItem.cefr_level.in_(ADVANCED_LEVELS)),
                        func.count(VocabularyItem.id).filter(VocabularyItem.created_at >= week_ago),
                    ).where(live)
                )
            ).one()
            categories = (
                await session.execute(
                    select(VocabularyItem.category, func.count(VocabularyItem.id))
                    .where(live)
                    .group_by(VocabularyItem.category)
                )
            ).all()
            levels = dict(
                (
                    await session.execute(
                        select(VocabularyItem.cefr_level, func.count(VocabularyItem.id))
                        .where(live)
                        .group_by(VocabularyItem.cefr_level)
                    )
                ).all()
            )
        by_category = sorted(categories, key=lambda row: (row[0] is None, -row[1], row[0] or ""))
        by_level = [(level, levels[level]) for level in (*CEFR_ORDER, None) if level in levels]
        return {
            "total": totals[0],
            "practicing": totals[1],
            "advanced": totals[2],
            "added_this_week": totals[3],
            "by_category": [{"category": category, "count": count} for category, count in by_category],
            "by_level": [{"cefr_level": level, "count": count} for level, count in by_level],
        }

    async def bulk(self, ids: list[UUID], action: str) -> int:
        """Activate, deactivate or archive live items; returns how many changed."""
        values = {
            "activate": {"is_active": True},
            "deactivate": {"is_active": False},
            "archive": {"is_active": False, "archived_at": datetime.now(UTC)},
        }[action]
        async with self._transaction(f"bulk_{action}") as session:
            result = await session.execute(
                update(VocabularyItem)
                .where(
                    VocabularyItem.id.in_(ids),
                    VocabularyItem.archived_at.is_(None),
                    # Items already in the requested state are not touched or counted.
                    *([VocabularyItem.is_active.is_(action == "deactivate")] if action != "archive" else []),
                )
                .values(**values, updated_at=func.now())
            )
            return result.rowcount or 0

    async def import_missing(self, entries: list[dict]) -> int:
        """Add entries whose term and type are not stored yet; returns how many were added.

        Archived items count as stored, so seeding never brings back something the learner removed.
        """
        async with self._transaction("import") as session:
            stored = set(
                (
                    await session.execute(select(VocabularyItem.normalized_term, VocabularyItem.item_type))
                ).tuples()
            )
            added = 0
            for entry in entries:
                key = (normalize_term(entry["term"]), entry["item_type"])
                if key in stored:
                    continue
                stored.add(key)
                session.add(VocabularyItem(**entry, normalized_term=key[0]))
                added += 1
            return added

    async def get(self, item_id: UUID) -> VocabularyRecord:
        async with self._transaction("get") as session:
            return record(await self._live(session, item_id))

    async def update(self, item_id: UUID, changes: VocabularyChanges) -> VocabularyRecord:
        async with self._transaction("update") as session:
            item = await self._live(session, item_id)
            for field, value in changes.items():
                if field in EDITABLE_FIELDS:
                    setattr(item, field, value)
            if "term" in changes:
                item.normalized_term = normalize_term(item.term)
                # A renamed item cannot list its new term as its own synonym.
                item.synonyms = renamed_synonyms(item.term, item.synonyms)
            await session.flush()
            await session.refresh(item)
            return record(item)

    async def archive(self, item_id: UUID) -> None:
        async with self._transaction("archive") as session:
            item = await self._live(session, item_id)
            item.archived_at = datetime.now(UTC)
            item.is_active = False

    async def active_items(self, limit: int) -> list[VocabularyRecord]:
        """Most recently changed active items first; used for the tutor and session panel."""
        async with self._transaction("active_items") as session:
            items = (
                await session.scalars(
                    select(VocabularyItem)
                    .where(VocabularyItem.archived_at.is_(None), VocabularyItem.is_active.is_(True))
                    .order_by(VocabularyItem.updated_at.desc(), VocabularyItem.id)
                    .limit(limit)
                )
            ).all()
            return [record(item) for item in items]

    async def needing_embeddings(self, model: str, limit: int) -> list[VocabularyRecord]:
        """Live items with no meaning vector, or one written by another model."""
        async with self._transaction("needing_embeddings") as session:
            items = (
                await session.scalars(
                    select(VocabularyItem)
                    .where(
                        VocabularyItem.archived_at.is_(None),
                        or_(
                            VocabularyItem.embedding.is_(None),
                            VocabularyItem.embedding_model.is_distinct_from(model),
                        ),
                    )
                    .order_by(VocabularyItem.created_at, VocabularyItem.id)
                    .limit(limit)
                )
            ).all()
            return [record(item) for item in items]

    async def save_embeddings(self, vectors: dict[UUID, list[float]], model: str) -> None:
        """Store meaning vectors without counting as an edit of the items."""
        async with self._transaction("save_embeddings") as session:
            for item_id, vector in vectors.items():
                await session.execute(
                    update(VocabularyItem)
                    .where(VocabularyItem.id == item_id)
                    .values(embedding=vector, embedding_model=model, updated_at=VocabularyItem.updated_at)
                )

    async def closest(
        self, vector: list[float], *, model: str, limit: int, exclude: list[UUID] | None = None
    ) -> list[VocabularyCandidate]:
        """Live items closest in meaning to `vector`; items being practiced rank slightly higher."""
        distance = VocabularyItem.embedding.cosine_distance(vector)
        conditions = [
            VocabularyItem.archived_at.is_(None),
            VocabularyItem.embedding.is_not(None),
            VocabularyItem.embedding_model == model,
        ]
        if exclude:
            conditions.append(VocabularyItem.id.not_in(exclude))
        boost = case((VocabularyItem.is_active.is_(True), PRACTICING_BOOST), else_=0.0)
        async with self._transaction("closest") as session:
            rows = (
                await session.execute(
                    select(
                        VocabularyItem.id,
                        VocabularyItem.term,
                        VocabularyItem.item_type,
                        VocabularyItem.part_of_speech,
                        VocabularyItem.definition,
                        VocabularyItem.is_active,
                        (1 - distance).label("score"),
                    )
                    .where(*conditions)
                    .order_by(distance - boost, VocabularyItem.id)
                    .limit(limit)
                )
            ).mappings()
            return [_candidate(row) for row in rows]

    @staticmethod
    async def _live(session: AsyncSession, item_id: UUID) -> VocabularyItem:
        item = await session.get(VocabularyItem, item_id)
        if item is None or item.archived_at is not None:
            raise VocabularyNotFound("This vocabulary item was not found.")
        return item


def record(item: VocabularyItem) -> VocabularyRecord:
    return {
        "id": item.id,
        "term": item.term,
        "item_type": item.item_type,
        "part_of_speech": item.part_of_speech,
        "definition": item.definition,
        "example_sentence": item.example_sentence,
        "category": item.category,
        "cefr_level": item.cefr_level,
        "synonyms": item.synonyms or [],
        "is_active": item.is_active,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def _candidate(row: RowMapping) -> VocabularyCandidate:
    return {
        "id": row["id"],
        "term": row["term"],
        "item_type": row["item_type"],
        "part_of_speech": row["part_of_speech"],
        "definition": row["definition"],
        "is_active": row["is_active"],
        "score": float(row["score"]),
    }
