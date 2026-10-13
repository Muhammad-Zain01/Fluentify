"""Default session active time to zero and disallow nulls."""

from alembic import op
import sqlalchemy as sa

revision = "c6a91f3b8d20"
down_revision = "b5e2d8f1a7c3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE sessions SET duration_seconds = 0 WHERE duration_seconds IS NULL")
    op.alter_column("sessions", "duration_seconds", existing_type=sa.Integer(),
                    nullable=False, server_default=sa.text("0"))


def downgrade() -> None:
    op.alter_column("sessions", "duration_seconds", existing_type=sa.Integer(),
                    nullable=True, server_default=None)
