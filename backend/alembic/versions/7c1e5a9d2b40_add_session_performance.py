"""add session performance

Revision ID: 7c1e5a9d2b40
Revises: 63b491de3de3
Create Date: 2026-10-13 18:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '7c1e5a9d2b40'
down_revision: Union[str, Sequence[str], None] = '63b491de3de3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('sessions', sa.Column('performance', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('sessions', 'performance')
