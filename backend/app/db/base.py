from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base; models register on Base.metadata for Alembic."""
