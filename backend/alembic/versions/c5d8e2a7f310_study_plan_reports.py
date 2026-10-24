"""Weekly reports become one study-plan format; earlier narrative fields are removed.

Older reports keep their period, scores and levels (the history chart), but their
narrative used other shapes, so their strengths and focus areas are cleared.
Refresh the report to get a study plan.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c5d8e2a7f310"
down_revision = "f4a9c2e7b631"
branch_labels = None
depends_on = None


def _jsonb(name: str) -> sa.Column:
    return sa.Column(name, postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb"))


def upgrade() -> None:
    op.add_column("progress_reports", _jsonb("skill_plan"))
    op.create_check_constraint(
        "ck_progress_reports_skill_plan", "progress_reports", "jsonb_typeof(skill_plan) = 'array'"
    )
    op.execute("UPDATE progress_reports SET strengths = '[]'::jsonb, focus_areas = '[]'::jsonb")
    op.drop_constraint("ck_progress_reports_priorities", "progress_reports")
    op.drop_constraint("ck_progress_reports_format_version", "progress_reports")
    for name in ("priorities", "format_version", "level_note", "next_steps"):
        op.drop_column("progress_reports", name)


def downgrade() -> None:
    # The removed narrative cannot be restored; the columns come back empty.
    op.add_column("progress_reports", sa.Column("level_note", sa.Text(), nullable=True))
    op.add_column("progress_reports", _jsonb("next_steps"))
    op.add_column(
        "progress_reports",
        sa.Column("format_version", sa.Integer(), nullable=False, server_default=sa.text("1")),
    )
    op.add_column("progress_reports", _jsonb("priorities"))
    op.create_check_constraint(
        "ck_progress_reports_format_version", "progress_reports", "format_version IN (1, 2)"
    )
    op.create_check_constraint(
        "ck_progress_reports_priorities", "progress_reports", "jsonb_typeof(priorities) = 'array'"
    )
    op.drop_constraint("ck_progress_reports_skill_plan", "progress_reports")
    op.drop_column("progress_reports", "skill_plan")
