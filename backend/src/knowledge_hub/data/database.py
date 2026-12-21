"""One SQLite database shared by FastAPI and Streamlit."""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from knowledge_hub.config.settings import SQLITE_DB_PATH

SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{SQLITE_DB_PATH}")
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    """Parent of the application tables defined in database_models.py."""
