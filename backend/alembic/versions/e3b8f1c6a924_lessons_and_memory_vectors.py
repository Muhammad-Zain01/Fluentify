"""Lessons, attempts, spaced reviews, study plans, and personal memory vectors."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "e3b8f1c6a924"
down_revision = "d2f7a9c4b816"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The vector type may live in another schema than the tables (isolated test schemas).
    schema = op.get_bind().scalar(
        sa.text(
            "SELECT n.nspname FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace "
            "WHERE e.extname = 'vector'"
        )
    )
    op.execute(f'ALTER TABLE personal_memories ADD COLUMN embedding "{schema}".vector(1536)')
    op.add_column("personal_memories", sa.Column("embedding_model", sa.Text(), nullable=True))

    op.create_table(
        "custom_lessons",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("spec", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("id ~ '^for-you-[a-z0-9-]{1,72}$'", name="ck_custom_lessons_id"),
    )
    op.create_table(
        "study_plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("days", sa.Integer(), nullable=False),
        sa.Column("per_day", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), server_default=sa.text("'active'"), nullable=False),
        sa.Column("needs", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('active', 'replaced')", name="ck_study_plans_status"),
        sa.CheckConstraint("per_day BETWEEN 3 AND 7", name="ck_study_plans_per_day"),
    )
    op.create_index(
        "uq_study_plans_active",
        "study_plans",
        ["status"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "study_plan_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("plan_id", sa.Uuid(), sa.ForeignKey("study_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("lesson_id", sa.String(80), nullable=False),
        sa.Column("planned_day", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("completed_on", sa.Date(), nullable=True),
        sa.CheckConstraint("status IN ('pending', 'done', 'skipped')", name="ck_study_plan_items_status"),
    )
    op.create_index("uq_study_plan_items_position", "study_plan_items", ["plan_id", "position"], unique=True)
    op.create_table(
        "lesson_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("lesson_id", sa.String(80), nullable=False),
        sa.Column("session_id", sa.Uuid(), sa.ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), server_default=sa.text("'lesson'"), nullable=False),
        sa.Column(
            "plan_item_id",
            sa.Uuid(),
            sa.ForeignKey("study_plan_items.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(16), server_default=sa.text("'active'"), nullable=False),
        sa.Column("phase", sa.String(32), nullable=False),
        sa.Column(
            "target_patterns", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("state", postgresql.JSONB(), nullable=False),
        sa.Column("result", postgresql.JSONB(), nullable=False),
        sa.Column("percent", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('lesson', 'review')", name="ck_lesson_attempts_kind"),
        sa.CheckConstraint("status IN ('active', 'completed', 'left')", name="ck_lesson_attempts_status"),
    )
    op.create_index("uq_lesson_attempts_session", "lesson_attempts", ["session_id"], unique=True)
    op.create_index("ix_lesson_attempts_lesson", "lesson_attempts", ["lesson_id", sa.text("started_at DESC")])
    op.create_table(
        "lesson_evidence",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "attempt_id", sa.Uuid(), sa.ForeignKey("lesson_attempts.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("phase", sa.String(32), nullable=False),
        sa.Column("required_uses", sa.Integer(), nullable=False),
        sa.Column("correct", sa.Integer(), nullable=False),
        sa.Column("hint_level", sa.Integer(), nullable=True),
        sa.Column("trigger_level", sa.Integer(), nullable=False),
        sa.Column("self_repaired", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("new_sentence", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_lesson_evidence_attempt", "lesson_evidence", ["attempt_id", "id"])
    op.create_table(
        "lesson_reviews",
        sa.Column("lesson_id", sa.String(80), primary_key=True),
        sa.Column("stage", sa.Integer(), nullable=False),
        sa.Column("next_review_on", sa.Date(), nullable=True),
        sa.Column("last_result", sa.String(16), nullable=True),
        sa.Column("history", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("stage >= 1", name="ck_lesson_reviews_stage"),
    )


def downgrade() -> None:
    op.drop_table("lesson_reviews")
    op.drop_index("ix_lesson_evidence_attempt", table_name="lesson_evidence")
    op.drop_table("lesson_evidence")
    op.drop_index("ix_lesson_attempts_lesson", table_name="lesson_attempts")
    op.drop_index("uq_lesson_attempts_session", table_name="lesson_attempts")
    op.drop_table("lesson_attempts")
    op.drop_index("uq_study_plan_items_position", table_name="study_plan_items")
    op.drop_table("study_plan_items")
    op.drop_index("uq_study_plans_active", table_name="study_plans")
    op.drop_table("study_plans")
    op.drop_table("custom_lessons")
    op.drop_column("personal_memories", "embedding_model")
    op.drop_column("personal_memories", "embedding")
