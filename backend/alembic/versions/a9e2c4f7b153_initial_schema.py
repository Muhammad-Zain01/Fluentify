"""Create the whole database schema.

The revision ID is the newest one from before the earlier migrations were
combined, so a database that was already up to date needs no change.

Revision ID: a9e2c4f7b153
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a9e2c4f7b153"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Vocabulary and memory search by meaning. The server needs the pgvector files installed.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "ai_settings",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("llm_provider", sa.String(length=16), nullable=False),
        sa.Column("chat_model", sa.String(length=120), nullable=False),
        sa.Column("helper_model", sa.String(length=120), nullable=False),
        sa.Column("stt_provider", sa.String(length=16), nullable=False),
        sa.Column("stt_model", sa.String(length=120), nullable=False),
        sa.Column("tts_provider", sa.String(length=16), nullable=False),
        sa.Column("tts_model", sa.String(length=120), nullable=False),
        sa.Column("tts_voice", sa.String(length=120), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_ai_settings_single_row"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "custom_lessons",
        sa.Column("id", sa.String(length=80), nullable=False),
        sa.Column("spec", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("id ~ '^for-you-[a-z0-9-]{1,72}$'", name="ck_custom_lessons_id"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "learner_settings",
        sa.Column("id", sa.Integer(), server_default=sa.text("1"), autoincrement=False, nullable=False),
        sa.Column("full_name", sa.String(length=60), server_default=sa.text("''"), nullable=False),
        sa.Column("daily_goal_minutes", sa.Integer(), server_default=sa.text("30"), nullable=False),
        sa.Column(
            "difficulty", sa.String(length=16), server_default=sa.text("'intermediate'"), nullable=False
        ),
        sa.Column("voice_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "difficulty IN ('beginner', 'intermediate', 'advanced')", name="ck_learner_settings_difficulty"
        ),
        sa.CheckConstraint(
            "voice_id IS NULL OR voice_id ~ '^(af|bf)_[a-z]+$'", name="ck_learner_settings_voice"
        ),
        sa.CheckConstraint(
            "daily_goal_minutes IN (10, 15, 20, 30, 45, 60)", name="ck_learner_settings_daily_goal"
        ),
        sa.CheckConstraint("full_name = btrim(full_name)", name="ck_learner_settings_name_trimmed"),
        sa.CheckConstraint("id = 1", name="ck_learner_settings_singleton"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "lesson_reviews",
        sa.Column("lesson_id", sa.String(length=80), nullable=False),
        sa.Column("stage", sa.Integer(), nullable=False),
        sa.Column("next_review_on", sa.Date(), nullable=True),
        sa.Column("last_result", sa.String(length=16), nullable=True),
        sa.Column("history", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("stage >= 1", name="ck_lesson_reviews_stage"),
        sa.PrimaryKeyConstraint("lesson_id"),
    )
    op.create_table(
        "mistake_patterns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(length=16), nullable=False),
        sa.Column("pattern_key", sa.String(length=60), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("occurrence_count", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "recent_examples", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "first_seen_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "last_seen_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "category IN ('grammar', 'vocabulary', 'fluency')", name="ck_mistake_patterns_category"
        ),
        sa.CheckConstraint(
            "jsonb_typeof(recent_examples) = 'array'", name="ck_mistake_patterns_examples_array"
        ),
        sa.CheckConstraint("pattern_key ~ '^[a-z_]{1,60}$'", name="ck_mistake_patterns_key_format"),
        sa.CheckConstraint("occurrence_count >= 1", name="ck_mistake_patterns_count_positive"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_mistake_patterns_frequent",
        "mistake_patterns",
        [sa.literal_column("occurrence_count DESC")],
        unique=False,
    )
    op.create_index(
        "ix_mistake_patterns_recent",
        "mistake_patterns",
        [sa.literal_column("last_seen_at DESC")],
        unique=False,
    )
    op.create_index(
        "uq_mistake_patterns_category_key", "mistake_patterns", ["category", "pattern_key"], unique=True
    )
    op.create_table(
        "personal_memories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("memory_key", sa.String(length=80), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("value", sa.String(length=300), nullable=False),
        sa.Column("evidence", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'active'"), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=True),
        sa.Column("manually_edited", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column(
            "last_confirmed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("embedding", Vector(1536), nullable=True),
        sa.Column("embedding_model", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "category IN ('work', 'education', 'family_people', 'location', 'interests', 'language_background', 'life_events', 'learning', 'feedback')",
            name="ck_personal_memories_category",
        ),
        sa.CheckConstraint(
            "kind IN ('fact', 'goal', 'preference', 'event')", name="ck_personal_memories_kind"
        ),
        sa.CheckConstraint(
            "memory_key ~ '^[a-z]+\\.[a-z0-9_]{1,60}$'", name="ck_personal_memories_key_format"
        ),
        sa.CheckConstraint("status IN ('active', 'completed', 'past')", name="ck_personal_memories_status"),
        sa.CheckConstraint("value = btrim(value) AND value <> ''", name="ck_personal_memories_value_trimmed"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_personal_memories_kind_status",
        "personal_memories",
        ["kind", "status", sa.literal_column("last_confirmed_at DESC")],
        unique=False,
    )
    op.create_index("uq_personal_memories_key", "personal_memories", ["memory_key"], unique=True)
    op.create_table(
        "progress_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("session_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("learner_messages", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("learner_words", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("cefr", sa.Numeric(precision=3, scale=2), nullable=True),
        sa.Column("display_cefr", sa.Numeric(precision=3, scale=2), nullable=True),
        sa.Column("skills", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("metrics", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("top_patterns", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("skill_plan", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("strengths", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("focus_areas", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("error", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("jsonb_typeof(skill_plan) = 'array'", name="ck_progress_reports_skill_plan"),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'insufficient', 'failed')", name="ck_progress_reports_status"
        ),
        sa.CheckConstraint("cefr IS NULL OR cefr BETWEEN 1 AND 6.99", name="ck_progress_reports_cefr"),
        sa.CheckConstraint(
            "display_cefr IS NULL OR display_cefr BETWEEN 1 AND 6.99", name="ck_progress_reports_display_cefr"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_progress_reports_status_completed",
        "progress_reports",
        ["status", sa.literal_column("completed_at DESC")],
        unique=False,
    )
    op.create_index(
        "uq_progress_reports_running",
        "progress_reports",
        ["status"],
        unique=True,
        postgresql_where=sa.text("status = 'running'"),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("performance", postgresql.JSONB(), nullable=True),
        sa.Column("vocabulary", postgresql.JSONB(), nullable=True),
        sa.CheckConstraint("status IN ('active', 'completed')", name="ck_sessions_status"),
        sa.CheckConstraint("duration_seconds >= 0", name="ck_sessions_duration_nonnegative"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "study_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("days", sa.Integer(), nullable=False),
        sa.Column("per_day", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'active'"), nullable=False),
        sa.Column("needs", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('active', 'replaced')", name="ck_study_plans_status"),
        sa.CheckConstraint("per_day BETWEEN 3 AND 7", name="ck_study_plans_per_day"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_study_plans_active",
        "study_plans",
        ["status"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "vocabulary_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("term", sa.Text(), nullable=False),
        sa.Column("normalized_term", sa.Text(), nullable=False),
        sa.Column("item_type", sa.String(length=16), nullable=False),
        sa.Column("part_of_speech", sa.String(length=32), nullable=True),
        sa.Column("definition", sa.Text(), nullable=False),
        sa.Column("example_sentence", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=32), nullable=True),
        sa.Column("cefr_level", sa.String(length=2), nullable=True),
        sa.Column("synonyms", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("embedding", Vector(1536), nullable=True),
        sa.Column("embedding_model", sa.Text(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "cefr_level IN ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')", name="ck_vocabulary_items_cefr_level"
        ),
        sa.CheckConstraint(
            "item_type IN ('word', 'phrasal_verb', 'phrase', 'idiom')", name="ck_vocabulary_items_item_type"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_vocabulary_items_created_at", "vocabulary_items", ["created_at"], unique=False)
    op.create_index(
        "uq_vocabulary_items_term_type",
        "vocabulary_items",
        ["normalized_term", "item_type"],
        unique=True,
        postgresql_where=sa.text("archived_at IS NULL"),
    )
    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("parts", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        sa.CheckConstraint("sequence_number > 0", name="ck_messages_sequence_positive"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "sequence_number", name="uq_messages_session_sequence"),
    )
    op.create_table(
        "progress_segment_analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("first_sequence", sa.Integer(), nullable=False),
        sa.Column("last_sequence", sa.Integer(), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("learner_words", sa.Integer(), nullable=False),
        sa.Column("analysis", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("first_sequence <= last_sequence", name="ck_progress_segments_range"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_progress_segments_created_at", "progress_segment_analyses", ["created_at"], unique=False
    )
    op.create_index(
        "uq_progress_segments_key",
        "progress_segment_analyses",
        ["session_id", "first_sequence", "last_sequence", "prompt_version", "model"],
        unique=True,
    )
    op.create_table(
        "study_plan_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("lesson_id", sa.String(length=80), nullable=False),
        sa.Column("planned_day", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("completed_on", sa.Date(), nullable=True),
        sa.CheckConstraint("status IN ('pending', 'done', 'skipped')", name="ck_study_plan_items_status"),
        sa.ForeignKeyConstraint(["plan_id"], ["study_plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_study_plan_items_position", "study_plan_items", ["plan_id", "position"], unique=True)
    op.create_table(
        "lesson_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("lesson_id", sa.String(length=80), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), server_default=sa.text("'lesson'"), nullable=False),
        sa.Column("plan_item_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'active'"), nullable=False),
        sa.Column("phase", sa.String(length=32), nullable=False),
        sa.Column(
            "target_patterns", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("state", postgresql.JSONB(), nullable=False),
        sa.Column("result", postgresql.JSONB(), nullable=False),
        sa.Column("percent", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('lesson', 'review')", name="ck_lesson_attempts_kind"),
        sa.CheckConstraint("status IN ('active', 'completed', 'left')", name="ck_lesson_attempts_status"),
        sa.ForeignKeyConstraint(["plan_item_id"], ["study_plan_items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_lesson_attempts_lesson",
        "lesson_attempts",
        ["lesson_id", sa.literal_column("started_at DESC")],
        unique=False,
    )
    op.create_index("uq_lesson_attempts_session", "lesson_attempts", ["session_id"], unique=True)
    op.create_table(
        "lesson_evidence",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("phase", sa.String(length=32), nullable=False),
        sa.Column("required_uses", sa.Integer(), nullable=False),
        sa.Column("correct", sa.Integer(), nullable=False),
        sa.Column("hint_level", sa.Integer(), nullable=True),
        sa.Column("trigger_level", sa.Integer(), nullable=False),
        sa.Column("self_repaired", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("new_sentence", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["attempt_id"], ["lesson_attempts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_lesson_evidence_attempt", "lesson_evidence", ["attempt_id", "id"], unique=False)


def downgrade() -> None:
    # Dependants first. Dropping a table also drops its indexes.
    op.drop_table("lesson_evidence")
    op.drop_table("lesson_attempts")
    op.drop_table("study_plan_items")
    op.drop_table("progress_segment_analyses")
    op.drop_table("messages")
    op.drop_table("vocabulary_items")
    op.drop_table("study_plans")
    op.drop_table("sessions")
    op.drop_table("progress_reports")
    op.drop_table("personal_memories")
    op.drop_table("mistake_patterns")
    op.drop_table("lesson_reviews")
    op.drop_table("learner_settings")
    op.drop_table("custom_lessons")
    op.drop_table("ai_settings")
