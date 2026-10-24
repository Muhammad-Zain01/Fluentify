"""Add evidence-backed coaching without changing historical report content."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "f4a9c2e7b631"
down_revision = "e3b8f1c6a924"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing reports retain version 1 and all of their original narrative fields.
    op.add_column(
        "progress_reports",
        sa.Column("format_version", sa.Integer(), nullable=False, server_default=sa.text("1")),
    )
    op.add_column(
        "progress_reports",
        sa.Column("priorities", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    op.create_check_constraint(
        "ck_progress_reports_format_version", "progress_reports", "format_version IN (1, 2)"
    )
    op.create_check_constraint(
        "ck_progress_reports_priorities", "progress_reports", "jsonb_typeof(priorities) = 'array'"
    )


def downgrade() -> None:
    op.drop_constraint("ck_progress_reports_priorities", "progress_reports")
    op.drop_constraint("ck_progress_reports_format_version", "progress_reports")
    op.drop_column("progress_reports", "priorities")
    op.drop_column("progress_reports", "format_version")
