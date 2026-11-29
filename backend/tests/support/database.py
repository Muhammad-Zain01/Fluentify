"""Opt-in PostgreSQL test bases. Everything runs in a transaction that is rolled back."""

import unittest
from uuid import uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.lib.database import engine


class RolledBackDatabaseTest(unittest.IsolatedAsyncioTestCase):
    """The configured, migrated database. Repositories commit into savepoints."""

    async def asyncSetUp(self):
        self.connection = await engine.connect()
        self.transaction = await self.connection.begin()
        self.factory = async_sessionmaker(
            bind=self.connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )

    async def asyncTearDown(self):
        try:
            await self.transaction.rollback()
        finally:
            await self.connection.close()
            await engine.dispose()


class EmptySchemaTest(RolledBackDatabaseTest):
    """A new, empty schema built by the migration, for tests that need no existing rows."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.schema = "test_" + uuid4().hex
        await self.connection.execute(text(f'CREATE SCHEMA "{self.schema}"'))
        # `public` stays on the path for the pgvector column type.
        await self.connection.execute(text(f'SET LOCAL search_path TO "{self.schema}", public'))
        await self.migrate()

    async def migrate(self, *, downgrade: bool = False):
        scripts = ScriptDirectory.from_config(Config("alembic.ini"))
        revisions = list(scripts.walk_revisions())  # newest first
        if not downgrade:
            revisions.reverse()

        def run(connection):
            with Operations.context(MigrationContext.configure(connection)):
                for revision in revisions:
                    (revision.module.downgrade if downgrade else revision.module.upgrade)()

        await self.connection.run_sync(run)
