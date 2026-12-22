"""One SQLite database shared by FastAPI and Streamlit."""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from knowledge_hub.config.settings import SQLITE_DB_PATH

SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{SQLITE_DB_PATH}")
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    """Parent of the application tables defined in models.py."""


def initialize_database() -> None:
    """Create application tables when the FastAPI service starts."""
    from knowledge_hub.data import models  # noqa: F401 — register model tables

    Base.metadata.create_all(engine)
