"""Create long-term learner memory: personal facts and recurring mistake groups.

Both tables are new and stand alone (no message or session references), so
upgrade needs no data changes and downgrade only drops what upgrade created.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a1d4f6c8e2b7"
down_revision = "f9c5b8d3e021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "personal_memories",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("memory_key", sa.String(80), nullable=False),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("value", sa.String(300), nullable=False),
        sa.Column("evidence", sa.String(500), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'active'")),
        sa.Column("event_date", sa.Date(), nullable=True),
        sa.Column("manually_edited", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_confirmed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("kind IN ('fact', 'goal', 'preference', 'event')", name="ck_personal_memories_kind"),
        sa.CheckConstraint(
            "category IN ('work', 'education', 'family_people', 'location', 'interests', "
            "'language_background', 'life_events', 'learning', 'feedback')",
            name="ck_personal_memories_category",
        ),
        sa.CheckConstraint("status IN ('active', 'completed', 'past')", name="ck_personal_memories_status"),
        sa.CheckConstraint("memory_key ~ '^[a-z]+\\.[a-z0-9_]{1,60}$'", name="ck_personal_memories_key_format"),
        sa.CheckConstraint("value = btrim(value) AND value <> ''", name="ck_personal_memories_value_trimmed"),
    )
    op.create_index("uq_personal_memories_key", "personal_memories", ["memory_key"], unique=True)
    op.create_index(
        "ix_personal_memories_kind_status",
        "personal_memories",
        ["kind", "status", sa.text("last_confirmed_at DESC")],
    )

    op.create_table(
        "mistake_patterns",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("pattern_key", sa.String(60), nullable=False),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("occurrence_count", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column(
            "recent_examples",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("category IN ('grammar', 'vocabulary', 'fluency')", name="ck_mistake_patterns_category"),
        sa.CheckConstraint("pattern_key ~ '^[a-z_]{1,60}$'", name="ck_mistake_patterns_key_format"),
        sa.CheckConstraint("occurrence_count >= 1", name="ck_mistake_patterns_count_positive"),
        sa.CheckConstraint("jsonb_typeof(recent_examples) = 'array'", name="ck_mistake_patterns_examples_array"),
    )
    op.create_index(
        "uq_mistake_patterns_category_key", "mistake_patterns", ["category", "pattern_key"], unique=True
    )
    op.create_index("ix_mistake_patterns_recent", "mistake_patterns", [sa.text("last_seen_at DESC")])
    op.create_index("ix_mistake_patterns_frequent", "mistake_patterns", [sa.text("occurrence_count DESC")])


def downgrade() -> None:
    op.drop_table("mistake_patterns")
    op.drop_table("personal_memories")
