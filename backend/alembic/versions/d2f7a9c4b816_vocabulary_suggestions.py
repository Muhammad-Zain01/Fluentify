"""Store vocabulary meaning vectors and each session's live vocabulary suggestions."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "d2f7a9c4b816"
down_revision = "c8f2a6d4e913"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Needs the pgvector extension files on the PostgreSQL server (for example `brew install pgvector`).
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # The extension may live in another schema than the tables (isolated test schemas),
    # so the column type is named with the extension's schema.
    schema = op.get_bind().scalar(
        sa.text(
            "SELECT n.nspname FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace "
            "WHERE e.extname = 'vector'"
        )
    )
    op.execute(f'ALTER TABLE vocabulary_items ADD COLUMN embedding "{schema}".vector(1536)')
    op.add_column("vocabulary_items", sa.Column("embedding_model", sa.Text(), nullable=True))
    op.add_column("sessions", sa.Column("vocabulary", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("sessions", "vocabulary")
    op.drop_column("vocabulary_items", "embedding_model")
    op.drop_column("vocabulary_items", "embedding")
