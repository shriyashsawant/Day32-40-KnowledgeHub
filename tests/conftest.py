"""Keep API checkpoints, test data and vector searches outside the demo database."""

import os
from tempfile import TemporaryDirectory

import pytest
from sqlalchemy import create_engine

workspace = TemporaryDirectory()
os.environ["SQLITE_DB_PATH"] = workspace.name + "/checkpoints.sqlite"
os.environ["CHROMA_PATH"] = workspace.name + "/chroma"
os.environ["GOOGLE_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""


@pytest.fixture(autouse=True)
def isolated_database(tmp_path):
    from knowledge_hub.data.database import Base, SessionLocal, engine

    test_engine = create_engine(f"sqlite:///{tmp_path / 'test.sqlite'}")
    Base.metadata.create_all(test_engine)
    SessionLocal.configure(bind=test_engine)
    yield
    SessionLocal.configure(bind=engine)
    test_engine.dispose()
