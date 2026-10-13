"""create vocabulary items

Revision ID: a3f8c2d4e6b1
Revises: 7c1e5a9d2b40
Create Date: 2026-10-13 20:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a3f8c2d4e6b1'
down_revision: Union[str, Sequence[str], None] = '7c1e5a9d2b40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'vocabulary_items',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('term', sa.Text(), nullable=False),
        sa.Column('normalized_term', sa.Text(), nullable=False),
        sa.Column('item_type', sa.String(length=16), nullable=False),
        sa.Column('part_of_speech', sa.String(length=32), nullable=True),
        sa.Column('definition', sa.Text(), nullable=False),
        sa.Column('example_sentence', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint(
            "item_type IN ('word', 'phrasal_verb', 'phrase', 'idiom')", name='ck_vocabulary_items_item_type'
        ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_vocabulary_items_created_at', 'vocabulary_items', ['created_at'])
    op.create_index('uq_vocabulary_items_term_type', 'vocabulary_items', ['normalized_term', 'item_type'],
                    unique=True, postgresql_where=sa.text('archived_at IS NULL'))


def downgrade() -> None:
    op.drop_index('uq_vocabulary_items_term_type', table_name='vocabulary_items')
    op.drop_index('ix_vocabulary_items_created_at', table_name='vocabulary_items')
    op.drop_table('vocabulary_items')
