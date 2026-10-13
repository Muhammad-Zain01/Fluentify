"""Vocabulary library storage: create, list, edit, activate and archive items."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID

from asyncpg import PostgresError
from sqlalchemy import Text, cast, func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.vocabulary import normalize_term
from app.lib.logger import app_logger
from app.models import VocabularyItem

EDITABLE_FIELDS = (
    "term", "item_type", "part_of_speech", "definition", "example_sentence",
    "category", "cefr_level", "synonyms", "is_active",
)
SORTS = {
    "newest": (VocabularyItem.created_at.desc(), VocabularyItem.id),
    "oldest": (VocabularyItem.created_at.asc(), VocabularyItem.id),
    "term": (VocabularyItem.normalized_term.asc(), VocabularyItem.id),
}


class VocabularyError(RuntimeError):
    """Safe client-facing storage failure without SQL or connection details."""


class VocabularyNotFound(VocabularyError):
    pass


class DuplicateVocabulary(VocabularyError):
    pass


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class VocabularyStore:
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

    async def create(self, fields: dict) -> dict:
        async with self._transaction("create") as session:
            item = VocabularyItem(**fields, normalized_term=normalize_term(fields["term"]))
            session.add(item)
            await session.flush()
            await session.refresh(item)
            return record(item)

    async def list(self, *, status: str | None = None, item_type: str | None = None, category: str | None = None,
                   cefr_level: str | None = None, search: str | None = None,
                   sort: str = "newest", limit: int = 50, offset: int = 0) -> dict:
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
            conditions.append(or_(VocabularyItem.normalized_term.like(pattern, escape="\\"),
                                  VocabularyItem.definition.ilike(pattern, escape="\\"),
                                  cast(VocabularyItem.synonyms, Text).ilike(pattern, escape="\\")))
        async with self._transaction("list") as session:
            total = await session.scalar(select(func.count(VocabularyItem.id)).where(*conditions))
            items = (await session.scalars(
                select(VocabularyItem).where(*conditions).order_by(*SORTS[sort]).limit(limit).offset(offset)
            )).all()
            return {"items": [record(item) for item in items], "total": total or 0}

    async def import_missing(self, entries: list[dict]) -> int:
        """Add entries whose term and type are not stored yet; returns how many were added.

        Archived items count as stored, so seeding never brings back something the learner removed.
        """
        async with self._transaction("import") as session:
            stored = set((await session.execute(
                select(VocabularyItem.normalized_term, VocabularyItem.item_type)
            )).tuples())
            added = 0
            for entry in entries:
                key = (normalize_term(entry["term"]), entry["item_type"])
                if key in stored:
                    continue
                stored.add(key)
                session.add(VocabularyItem(**entry, normalized_term=key[0]))
                added += 1
            return added

    async def get(self, item_id: UUID) -> dict:
        async with self._transaction("get") as session:
            return record(await self._live(session, item_id))

    async def update(self, item_id: UUID, changes: dict) -> dict:
        async with self._transaction("update") as session:
            item = await self._live(session, item_id)
            for field, value in changes.items():
                if field in EDITABLE_FIELDS:
                    setattr(item, field, value)
            if "term" in changes:
                item.normalized_term = normalize_term(item.term)
                # A renamed item cannot list its new term as its own synonym.
                item.synonyms = [synonym for synonym in item.synonyms
                                 if normalize_term(synonym["term"]) != item.normalized_term]
            await session.flush()
            await session.refresh(item)
            return record(item)

    async def archive(self, item_id: UUID) -> None:
        async with self._transaction("archive") as session:
            item = await self._live(session, item_id)
            item.archived_at = datetime.now(UTC)
            item.is_active = False

    async def active_items(self, limit: int) -> list[dict]:
        """Most recently changed active items first; used for the tutor and session panel."""
        async with self._transaction("active_items") as session:
            items = (await session.scalars(
                select(VocabularyItem)
                .where(VocabularyItem.archived_at.is_(None), VocabularyItem.is_active.is_(True))
                .order_by(VocabularyItem.updated_at.desc(), VocabularyItem.id).limit(limit)
            )).all()
            return [record(item) for item in items]

    @staticmethod
    async def _live(session: AsyncSession, item_id: UUID) -> VocabularyItem:
        item = await session.get(VocabularyItem, item_id)
        if item is None or item.archived_at is not None:
            raise VocabularyNotFound("This vocabulary item was not found.")
        return item


def record(item: VocabularyItem) -> dict:
    return {
        "id": item.id, "term": item.term, "item_type": item.item_type, "part_of_speech": item.part_of_speech,
        "definition": item.definition, "example_sentence": item.example_sentence,
        "category": item.category, "cefr_level": item.cefr_level, "synonyms": item.synonyms or [],
        "is_active": item.is_active,
        "created_at": item.created_at, "updated_at": item.updated_at,
    }
