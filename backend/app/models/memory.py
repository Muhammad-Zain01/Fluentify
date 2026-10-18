"""Long-term learner memory: personal facts and recurring mistake groups.

Neither table links to messages or sessions: deleting a conversation never
erases what was learned about the learner. Memory keys and pattern keys are
validated by `app.domain`, so adding one needs no migration.
"""

from datetime import date, datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.contracts.vocabulary import EMBEDDING_DIMENSIONS
from app.lib.orm import Base


class PersonalMemory(Base):
    __tablename__ = "personal_memories"
    __table_args__ = (
        CheckConstraint("kind IN ('fact', 'goal', 'preference', 'event')", name="ck_personal_memories_kind"),
        CheckConstraint(
            "category IN ('work', 'education', 'family_people', 'location', 'interests', "
            "'language_background', 'life_events', 'learning', 'feedback')",
            name="ck_personal_memories_category",
        ),
        CheckConstraint("status IN ('active', 'completed', 'past')", name="ck_personal_memories_status"),
        CheckConstraint("memory_key ~ '^[a-z]+\\.[a-z0-9_]{1,60}$'", name="ck_personal_memories_key_format"),
        CheckConstraint("value = btrim(value) AND value <> ''", name="ck_personal_memories_value_trimmed"),
        Index("uq_personal_memories_key", "memory_key", unique=True),
        Index("ix_personal_memories_kind_status", "kind", "status", text("last_confirmed_at DESC")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    kind: Mapped[str] = mapped_column(String(16))
    category: Mapped[str] = mapped_column(String(32))
    memory_key: Mapped[str] = mapped_column(String(80))
    label: Mapped[str] = mapped_column(String(80))
    value: Mapped[str] = mapped_column(String(300))
    # The learner's own words that stated this memory.
    evidence: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'active'"))
    event_date: Mapped[date | None] = mapped_column(Date)
    # Set by a manual edit; automatic extraction then leaves the row unchanged.
    manually_edited: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Meaning vector of "label: value", so replies can recall the memories that fit the conversation.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIMENSIONS), deferred=True)
    # The model that wrote `embedding`; memories from another model are embedded again.
    embedding_model: Mapped[str | None] = mapped_column(Text)


class MistakePattern(Base):
    __tablename__ = "mistake_patterns"
    __table_args__ = (
        CheckConstraint(
            "category IN ('grammar', 'vocabulary', 'fluency')", name="ck_mistake_patterns_category"
        ),
        CheckConstraint("pattern_key ~ '^[a-z_]{1,60}$'", name="ck_mistake_patterns_key_format"),
        CheckConstraint("occurrence_count >= 1", name="ck_mistake_patterns_count_positive"),
        CheckConstraint("jsonb_typeof(recent_examples) = 'array'", name="ck_mistake_patterns_examples_array"),
        Index("uq_mistake_patterns_category_key", "category", "pattern_key", unique=True),
        Index("ix_mistake_patterns_recent", text("last_seen_at DESC")),
        Index("ix_mistake_patterns_frequent", text("occurrence_count DESC")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    category: Mapped[str] = mapped_column(String(16))
    pattern_key: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(String(80))
    # Learner messages that contained this mistake; it never decreases on its own.
    occurrence_count: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    # Newest first, at most MAX_RECENT_EXAMPLES:
    # [{"said": str, "better": str, "why": str?, "seen_at": ISO-8601}, ...]
    recent_examples: Mapped[list[dict]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
