"""Store ordered text and visual-card parts on tutor messages.

Downgrading drops the column: stored visual cards are lost, while each
message's ordinary text remains in `content`.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "d7b3e9a1c4f2"
down_revision = "c6a91f3b8d20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("parts", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "parts")
