"""SQLAlchemy model metadata, independent of database connection configuration."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
