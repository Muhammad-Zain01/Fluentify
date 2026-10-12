"""Shared async database engine and short-lived sessions."""

from collections.abc import AsyncIterator

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app import settings


class Base(DeclarativeBase):
    pass


try:
    database_url = make_url(settings.DATABASE_URL)
except ArgumentError:
    raise RuntimeError("Set a valid DATABASE_URL in backend/.env.") from None
if database_url.drivername != "postgresql+asyncpg":
    raise RuntimeError("DATABASE_URL must use the postgresql+asyncpg driver.")

engine = create_async_engine(
    database_url,
    pool_pre_ping=True,
    echo=False,
    hide_parameters=True,
    connect_args={"timeout": 5, "command_timeout": 10},
)
session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    """Yield one request session; callers explicitly commit their changes.

    For WebSockets, open a session_factory() context per operation instead of
    keeping this request dependency alive for the entire connection.
    """
    async with session_factory() as session:
        yield session
