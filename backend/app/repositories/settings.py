"""Short PostgreSQL transactions for loading and patching learner settings."""

from asyncpg import PostgresError
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contracts.settings import SettingsChanges, SettingsError
from app.domain.settings import LearnerPreferences
from app.lib.logger import app_logger
from app.models import LearnerSettings


def preferences(row: LearnerSettings) -> LearnerPreferences:
    return LearnerPreferences(
        full_name=row.full_name,
        daily_goal_minutes=row.daily_goal_minutes,
        difficulty=row.difficulty,
        voice_id=row.voice_id,
    )


class SettingsRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def load(self) -> LearnerPreferences:
        try:
            async with self._session_factory() as session:
                row = await session.get(LearnerSettings, 1)
                return preferences(row) if row is not None else LearnerPreferences()
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.settings.failed", exception=error, operation="load")
            raise SettingsError(
                "Settings are unavailable. Check the database and run alembic upgrade head."
            ) from None

    async def patch(self, fields: SettingsChanges) -> LearnerPreferences:
        try:
            async with self._session_factory.begin() as session:
                statement = insert(LearnerSettings).values(id=1, **fields)
                statement = statement.on_conflict_do_update(
                    index_elements=[LearnerSettings.id],
                    set_={**fields, "updated_at": func.clock_timestamp()},
                ).returning(LearnerSettings)
                row = (await session.scalars(statement)).one()
                saved = preferences(row)
            # The transaction has committed before the service can publish this value.
            return saved
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.settings.failed", exception=error, operation="save")
            raise SettingsError("Settings could not be saved. Please try again.") from None
