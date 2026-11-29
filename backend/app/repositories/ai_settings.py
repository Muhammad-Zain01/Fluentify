"""Short PostgreSQL transactions for the single AI settings row."""

from dataclasses import asdict, fields

from asyncpg import PostgresError
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contracts.ai_settings import AiSettingsError
from app.domain.ai_settings import AiPreferences
from app.lib.logger import app_logger
from app.models import AiSettings


class AiSettingsRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def load(self) -> AiPreferences:
        try:
            async with self._session_factory() as session:
                row = await session.get(AiSettings, 1)
                if row is None:
                    return AiPreferences()
                return AiPreferences(**{f.name: getattr(row, f.name) for f in fields(AiPreferences)})
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.ai_settings.failed", exception=error, operation="load")
            raise AiSettingsError(
                "AI settings are unavailable. Check the database and run alembic upgrade head."
            ) from None

    async def save(self, preferences: AiPreferences) -> AiPreferences:
        values = asdict(preferences)
        try:
            async with self._session_factory.begin() as session:
                statement = insert(AiSettings).values(id=1, **values)
                await session.execute(
                    statement.on_conflict_do_update(
                        index_elements=[AiSettings.id],
                        set_={**values, "updated_at": func.clock_timestamp()},
                    )
                )
            return preferences
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.ai_settings.failed", exception=error, operation="save")
            raise AiSettingsError("AI settings could not be saved. Please try again.") from None
