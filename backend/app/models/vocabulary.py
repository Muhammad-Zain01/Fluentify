"""Learner vocabulary: words, phrasal verbs, phrases and idioms."""

from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.contracts.vocabulary import EMBEDDING_DIMENSIONS
from app.lib.orm import Base


class VocabularyItem(Base):
    __tablename__ = "vocabulary_items"
    __table_args__ = (
        CheckConstraint(
            "item_type IN ('word', 'phrasal_verb', 'phrase', 'idiom')", name="ck_vocabulary_items_item_type"
        ),
        CheckConstraint(
            "cefr_level IN ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')", name="ck_vocabulary_items_cefr_level"
        ),
        # Archived rows keep their term so a new item with the same text can be added.
        Index(
            "uq_vocabulary_items_term_type",
            "normalized_term",
            "item_type",
            unique=True,
            postgresql_where=text("archived_at IS NULL"),
        ),
        Index("ix_vocabulary_items_created_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    term: Mapped[str] = mapped_column(Text)
    normalized_term: Mapped[str] = mapped_column(Text)
    item_type: Mapped[str] = mapped_column(String(16))
    part_of_speech: Mapped[str | None] = mapped_column(String(32))
    definition: Mapped[str] = mapped_column(Text)
    example_sentence: Mapped[str | None] = mapped_column(Text)
    # Topic slug from app.domain.vocabulary.CATEGORIES; validated by the API, not the database,
    # so new categories need no migration.
    category: Mapped[str | None] = mapped_column(String(32))
    cefr_level: Mapped[str | None] = mapped_column(String(2))
    # [{"term": str, "note": str | None}, ...]: similar words to recognise, not separate items.
    synonyms: Mapped[list[dict]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    # Meaning vector for live suggestions, written after the item is saved; null until then.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIMENSIONS), deferred=True)
    # The model that wrote `embedding`; items from another model are embedded again.
    embedding_model: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
