from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from knowledge_hub.config.settings import SQLITE_DB_PATH
from knowledge_hub.data.models import Base

SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{SQLITE_DB_PATH}")
SessionLocal = sessionmaker(bind=engine)


def initialize_database() -> None:
    """Create application tables when the FastAPI service starts."""
    Base.metadata.create_all(engine)
