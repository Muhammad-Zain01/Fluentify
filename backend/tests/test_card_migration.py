"""Exercise correction-card data migration against an isolated PostgreSQL schema."""

import json
import os
import unittest
from uuid import uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.domain.learning_ui import validate_parts
from app.lib.database import engine


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in PostgreSQL checks")
class CorrectionCardMigrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_conversion_preserves_order_current_cards_and_unrecognized_data(self):
        self.addAsyncCleanup(engine.dispose)
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                schema = "cards_test_" + uuid4().hex
                await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
                await connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                revisions = list(
                    reversed(list(ScriptDirectory.from_config(Config("alembic.ini")).walk_revisions()))
                )
                index = next(i for i, revision in enumerate(revisions) if revision.revision == "f9c5b8d3e021")

                def migrate(sync_connection, revisions):
                    with Operations.context(MigrationContext.configure(sync_connection)):
                        for revision in revisions:
                            revision.module.upgrade()

                await connection.run_sync(migrate, revisions[:index])
                session_id = uuid4()
                await connection.execute(text("INSERT INTO sessions (id) VALUES (:id)"), {"id": session_id})
                old_data = {"original": "I go", "corrected": "I went", "reason": "Past tense."}
                current = {"type": "correction", "data": {"items": [old_data]}}
                plain = {"type": "text", "data": {"text": "Use the past tense."}}
                old = {"type": "correction", "data": old_data}
                without_reason = {"type": "correction", "data": {"original": "He go", "corrected": "He goes"}}
                extra_key = {"type": "correction", "data": {**old_data, "unknown": "preserve"}}
                payloads = [
                    [plain, old, without_reason, plain],
                    [current],
                    [extra_key],
                    [{"type": "correction", "data": {}}],
                    [{"type": "correction", "data": "invalid"}],
                    [{"type": "correction", "data": ["invalid"]}],
                    [{"type": "unknown", "data": old_data}],
                    [],
                    None,
                    {},
                    "invalid",
                    [None, 1, "invalid"],
                    [{"type": "correction", "data": {"items": [old_data, without_reason["data"]]}}],
                ]
                for sequence, parts in enumerate(payloads, 1):
                    await connection.execute(
                        text(
                            "INSERT INTO messages (id, session_id, sequence_number, role, content, parts) "
                            "VALUES (:id, :session, :sequence, 'assistant', 'Original text', CAST(:parts AS jsonb))"
                        ),
                        {
                            "id": uuid4(),
                            "session": session_id,
                            "sequence": sequence,
                            "parts": json.dumps(parts),
                        },
                    )
                # SQL NULL is distinct from JSON null, and must remain SQL NULL.
                null_id = uuid4()
                await connection.execute(
                    text(
                        "INSERT INTO messages (id, session_id, sequence_number, role, content) "
                        "VALUES (:id, :session, :sequence, 'assistant', 'Original text')"
                    ),
                    {"id": null_id, "session": session_id, "sequence": len(payloads) + 1},
                )
                migration = revisions[index]
                await connection.run_sync(migrate, [migration])
                expected = [
                    [
                        plain,
                        current,
                        {"type": "correction", "data": {"items": [without_reason["data"]]}},
                        plain,
                    ],
                    *payloads[1:],
                    None,
                ]

                async def assert_stored():
                    rows = (
                        await connection.execute(
                            text("SELECT content, parts FROM messages ORDER BY sequence_number")
                        )
                    ).all()
                    self.assertEqual([row.content for row in rows], ["Original text"] * len(expected))
                    self.assertEqual([row.parts for row in rows], expected)
                    self.assertEqual(validate_parts(rows[0].parts), expected[0])
                    self.assertTrue(
                        await connection.scalar(
                            text("SELECT parts IS NULL FROM messages WHERE id = :id"), {"id": null_id}
                        )
                    )

                await assert_stored()
                # Re-running and downgrading preserve data, including multi-fix cards.
                await connection.run_sync(migrate, [migration])

                def downgrade(sync_connection):
                    with Operations.context(MigrationContext.configure(sync_connection)):
                        migration.module.downgrade()

                await connection.run_sync(downgrade)
                await assert_stored()
            finally:
                await transaction.rollback()
