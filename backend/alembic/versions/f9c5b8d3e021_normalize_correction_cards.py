"""Normalize stored single-fix correction cards to the items format.

Run before starting the backend that accepts only the current card schema.
Text, part order, current cards and unrecognized data are preserved. Downgrade
keeps the normalized data: the preceding reader already accepts this format.
"""

from alembic import op

revision = "f9c5b8d3e021"
down_revision = "e8a4c7b2d910"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        WITH normalized AS (
            SELECT messages.id,
                   jsonb_agg(
                       CASE WHEN part->>'type' = 'correction'
                                 AND jsonb_typeof(part->'data') = 'object'
                                 AND part->'data' <> '{}'::jsonb
                                 AND (CASE WHEN jsonb_typeof(part->'data') = 'object'
                                           THEN part->'data' ELSE '{}'::jsonb END
                                      - ARRAY['original', 'corrected', 'reason']) = '{}'::jsonb
                            THEN jsonb_set(part, '{data}',
                                           jsonb_build_object('items', jsonb_build_array(part->'data')))
                            ELSE part
                       END ORDER BY position
                   ) AS parts
            FROM messages
            CROSS JOIN LATERAL jsonb_array_elements(
                CASE WHEN jsonb_typeof(messages.parts) = 'array'
                     THEN messages.parts ELSE '[]'::jsonb END
            ) WITH ORDINALITY AS elements(part, position)
            GROUP BY messages.id
        )
        UPDATE messages SET parts = normalized.parts
        FROM normalized
        WHERE messages.id = normalized.id
          AND messages.parts IS DISTINCT FROM normalized.parts
    """)


def downgrade() -> None:
    # Both readers accept the normalized items format; do not rewrite user data.
    pass
