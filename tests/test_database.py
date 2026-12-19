from sqlalchemy import inspect

from knowledge_hub.config.settings import SQLITE_DB_PATH
from knowledge_hub.data.database import Base, SessionLocal, engine


def test_one_engine_and_six_application_tables():
    assert engine.url.database == str(SQLITE_DB_PATH)
    with SessionLocal() as db:
        assert (
            set(inspect(db.get_bind()).get_table_names())
            == set(Base.metadata.tables)
            == {
                "chat_sessions",
                "chat_messages",
                "claim_submissions",
                "claim_events",
                "review_requests",
                "review_decisions",
            }
        )


def test_fresh_session_table_has_no_summary_columns():
    with SessionLocal() as db:
        columns = inspect(db.get_bind()).get_columns("chat_sessions")
        assert {c["name"] for c in columns} == {"user_id", "session_id", "created_at"}
