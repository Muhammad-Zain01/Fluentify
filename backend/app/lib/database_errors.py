"""What a failed database operation can raise, for translating into safe errors."""

from asyncpg import PostgresError
from sqlalchemy.exc import SQLAlchemyError

DATABASE_ERRORS = (SQLAlchemyError, PostgresError, OSError, TimeoutError)
