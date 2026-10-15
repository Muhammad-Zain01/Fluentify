"""Create weekly progress reports and their cached segment analyses.

Both tables are new. Segment analyses are a cache that can be rebuilt, so they
cascade with their session; reports reference no conversation rows.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "b7e3c9d1f4a2"
down_revision = "a1d4f6c8e2b7"
branch_labels = None
depends_on = None


def _jsonb(name: str, default: str) -> sa.Column:
    return sa.Column(name, postgresql.JSONB(), nullable=False, server_default=sa.text(f"'{default}'::jsonb"))


def upgrade() -> None:
    op.create_table(
        "progress_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("session_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("learner_messages", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("learner_words", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("cefr", sa.Numeric(3, 2), nullable=True),
        sa.Column("display_cefr", sa.Numeric(3, 2), nullable=True),
        _jsonb("skills", "[]"),
        _jsonb("metrics", "{}"),
        _jsonb("top_patterns", "[]"),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("level_note", sa.Text(), nullable=True),
        _jsonb("strengths", "[]"),
        _jsonb("focus_areas", "[]"),
        _jsonb("next_steps", "[]"),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("prompt_version", sa.String(32), nullable=False),
        sa.Column("error", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'insufficient', 'failed')", name="ck_progress_reports_status"
        ),
        sa.CheckConstraint("cefr IS NULL OR cefr BETWEEN 1 AND 6.99", name="ck_progress_reports_cefr"),
        sa.CheckConstraint(
            "display_cefr IS NULL OR display_cefr BETWEEN 1 AND 6.99", name="ck_progress_reports_display_cefr"
        ),
    )
    op.create_index(
        "ix_progress_reports_status_completed", "progress_reports", ["status", sa.text("completed_at DESC")]
    )
    op.create_index(
        "uq_progress_reports_running",
        "progress_reports",
        ["status"],
        unique=True,
        postgresql_where=sa.text("status = 'running'"),
    )

    op.create_table(
        "progress_segment_analyses",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("session_id", sa.Uuid(), sa.ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("first_sequence", sa.Integer(), nullable=False),
        sa.Column("last_sequence", sa.Integer(), nullable=False),
        sa.Column("prompt_version", sa.String(32), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("learner_words", sa.Integer(), nullable=False),
        sa.Column("analysis", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("first_sequence <= last_sequence", name="ck_progress_segments_range"),
    )
    op.create_index(
        "uq_progress_segments_key",
        "progress_segment_analyses",
        ["session_id", "first_sequence", "last_sequence", "prompt_version", "model"],
        unique=True,
    )
    op.create_index("ix_progress_segments_created_at", "progress_segment_analyses", ["created_at"])


def downgrade() -> None:
    op.drop_table("progress_segment_analyses")
    op.drop_table("progress_reports")
