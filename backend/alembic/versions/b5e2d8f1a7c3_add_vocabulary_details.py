"""add vocabulary category, level and synonyms

Revision ID: b5e2d8f1a7c3
Revises: a3f8c2d4e6b1
Create Date: 2026-10-13 22:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'b5e2d8f1a7c3'
down_revision: Union[str, Sequence[str], None] = 'a3f8c2d4e6b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('vocabulary_items', sa.Column('category', sa.String(length=32), nullable=True))
    op.add_column('vocabulary_items', sa.Column('cefr_level', sa.String(length=2), nullable=True))
    op.add_column('vocabulary_items', sa.Column(
        'synonyms', postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False,
    ))
    op.create_check_constraint(
        'ck_vocabulary_items_cefr_level', 'vocabulary_items', "cefr_level IN ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')",
    )


def downgrade() -> None:
    op.drop_constraint('ck_vocabulary_items_cefr_level', 'vocabulary_items', type_='check')
    op.drop_column('vocabulary_items', 'synonyms')
    op.drop_column('vocabulary_items', 'cefr_level')
    op.drop_column('vocabulary_items', 'category')
