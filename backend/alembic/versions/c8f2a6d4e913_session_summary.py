"""Add a one-line conversation summary next to the session title."""

from alembic import op
import sqlalchemy as sa

revision = "c8f2a6d4e913"
down_revision = "b7e3c9d1f4a2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sessions", sa.Column("summary", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("sessions", "summary")
