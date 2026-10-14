"""Create single-learner settings with typed, constrained fields."""

from alembic import op
import sqlalchemy as sa

revision = "e8a4c7b2d910"
down_revision = "d7b3e9a1c4f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learner_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False, server_default=sa.text("1")),
        sa.Column("full_name", sa.String(60), nullable=False, server_default=sa.text("''")),
        sa.Column("daily_goal_minutes", sa.Integer(), nullable=False, server_default=sa.text("30")),
        sa.Column("difficulty", sa.String(16), nullable=False, server_default=sa.text("'intermediate'")),
        sa.Column("voice_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="ck_learner_settings_singleton"),
        sa.CheckConstraint("full_name = btrim(full_name)", name="ck_learner_settings_name_trimmed"),
        sa.CheckConstraint("daily_goal_minutes IN (10, 15, 20, 30, 45, 60)", name="ck_learner_settings_daily_goal"),
        sa.CheckConstraint("difficulty IN ('beginner', 'intermediate', 'advanced')", name="ck_learner_settings_difficulty"),
        sa.CheckConstraint("voice_id IS NULL OR voice_id ~ '^(af|bf)_[a-z]+$'", name="ck_learner_settings_voice"),
    )


def downgrade() -> None:
    op.drop_table("learner_settings")
