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


def logged_in_app(role="customer"):
    """Create a Streamlit test session with a valid app-level demo identity."""
    from streamlit.testing.v1 import AppTest
    from knowledge_hub.api.auth import create_access_token

    username = {"customer": "customer", "claims_officer": "officer", "claims_reviewer": "reviewer"}[role]
    app = AppTest.from_file("../frontend/app.py", default_timeout=15)
    app.session_state["access_token"] = create_access_token(username, role)
    return app.run()


@pytest.fixture(autouse=True)
def isolated_database(tmp_path):
    from knowledge_hub.data.claim_and_policy_records import initialize_data
    from knowledge_hub.data.database import Base, SessionLocal, engine

    test_engine = create_engine(f"sqlite:///{tmp_path / 'test.sqlite'}")
    Base.metadata.create_all(test_engine)
    SessionLocal.configure(bind=test_engine)
    initialize_data()
    yield
    SessionLocal.configure(bind=engine)
    test_engine.dispose()
