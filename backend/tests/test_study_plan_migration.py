"""The study-plan migration removes the earlier report narrative and keeps scores."""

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

VERSIONS = Path(__file__).resolve().parents[1] / "alembic/versions"


def load(name):
    spec = importlib.util.spec_from_file_location(name, VERSIONS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in local PostgreSQL checks")
class StudyPlanMigrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_upgrade_clears_old_narrative_and_keeps_scores(self):
        coaching, study_plan = load("f4a9c2e7b631_progress_coaching"), load("c5d8e2a7f310_study_plan_reports")

        def migrate(connection, migration, direction):
            with Operations.context(MigrationContext.configure(connection)):
                getattr(migration, direction)()

        async def columns():
            rows = await connection.execute(
                text(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = 'progress_reports'"
                )
            )
            return {row[0] for row in rows}

        connection = await engine.connect()
        transaction = await connection.begin()
        try:
            schema = f"test_study_plan_{uuid4().hex}"
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            await connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
            await connection.execute(
                text("""CREATE TABLE progress_reports (
                id integer PRIMARY KEY, cefr double precision, summary text, level_note text,
                strengths jsonb, focus_areas jsonb, next_steps jsonb)""")
            )
            await connection.execute(
                text("""INSERT INTO progress_reports VALUES (1, 3.4, 'Original summary.', 'Note.',
                CAST(:old AS jsonb), CAST(:old AS jsonb), CAST(:steps AS jsonb))"""),
                {"old": json.dumps([{"title": "Old shape"}]), "steps": json.dumps(["Old advice."])},
            )
            await connection.run_sync(lambda conn: migrate(conn, coaching, "upgrade"))
            await connection.run_sync(lambda conn: migrate(conn, study_plan, "upgrade"))
            row = (
                await connection.execute(
                    text("""SELECT cefr, summary, strengths::text, focus_areas::text, skill_plan::text
                    FROM progress_reports WHERE id = 1""")
                )
            ).one()
            self.assertEqual(
                (row.cefr, row.summary, *(json.loads(value) for value in row[2:])),
                (3.4, "Original summary.", [], [], []),
            )
            self.assertFalse({"level_note", "next_steps", "priorities", "format_version"} & await columns())
            await connection.run_sync(lambda conn: migrate(conn, study_plan, "downgrade"))
            self.assertNotIn("skill_plan", await columns())
            self.assertTrue({"level_note", "next_steps", "priorities", "format_version"} <= await columns())
        finally:
            await transaction.rollback()
            await connection.close()
            await engine.dispose()
