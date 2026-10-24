"""The additive coaching migration must preserve historical report content."""

import importlib.util
import json
import os
import unittest
from pathlib import Path
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text

from app.lib.database import engine


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in local PostgreSQL checks")
class CoachingMigrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_upgrade_and_downgrade_preserve_original_report_fields(self):
        migration_path = (
            Path(__file__).resolve().parents[1] / "alembic/versions/f4a9c2e7b631_progress_coaching.py"
        )
        spec = importlib.util.spec_from_file_location("progress_coaching_migration", migration_path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        original = {
            "summary": "Original summary.",
            "level_note": "Original explanation.",
            "strengths": [{"title": "Clear reasons", "example": "because it helps"}],
            "focus_areas": [{"title": "Articles", "example": "a engineer", "better": "an engineer"}],
            "next_steps": ["Original practice advice."],
        }

        def migrate(connection, direction):
            with Operations.context(MigrationContext.configure(connection)):
                getattr(migration, direction)()

        connection = await engine.connect()
        transaction = await connection.begin()
        try:
            schema = f"test_coaching_{uuid4().hex}"
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            await connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
            await connection.execute(
                text("""CREATE TABLE progress_reports (
                id integer PRIMARY KEY, summary text, level_note text,
                strengths jsonb, focus_areas jsonb, next_steps jsonb)""")
            )
            await connection.execute(
                text("""INSERT INTO progress_reports VALUES
                (1, :summary, :level_note, CAST(:strengths AS jsonb),
                 CAST(:focus_areas AS jsonb), CAST(:next_steps AS jsonb))"""),
                {
                    key: json.dumps(value) if isinstance(value, list) else value
                    for key, value in original.items()
                },
            )
            for direction in ("upgrade", "downgrade", "upgrade"):
                await connection.run_sync(lambda conn: migrate(conn, direction))
                row = (
                    await connection.execute(
                        text("""SELECT summary, level_note,
                    strengths::text, focus_areas::text, next_steps::text FROM progress_reports WHERE id=1""")
                    )
                ).one()
                actual = dict(row._mapping)
                for key in ("strengths", "focus_areas", "next_steps"):
                    actual[key] = json.loads(actual[key])
                self.assertEqual(actual, original)
                if direction == "upgrade":
                    version, priorities = (
                        await connection.execute(
                            text("SELECT format_version, priorities::text FROM progress_reports WHERE id=1")
                        )
                    ).one()
                    self.assertEqual((version, json.loads(priorities)), (1, []))
        finally:
            await transaction.rollback()
            await connection.close()
            await engine.dispose()
