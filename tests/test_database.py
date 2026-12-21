from sqlalchemy import inspect

from knowledge_hub.config.settings import SQLITE_DB_PATH
from knowledge_hub.data.database import Base, SessionLocal, engine


def test_one_engine_and_eight_application_tables():
    assert engine.url.database == str(SQLITE_DB_PATH)
    with SessionLocal() as db:
        assert (
            set(inspect(db.get_bind()).get_table_names())
            == set(Base.metadata.tables)
            == {
                "chat_sessions",
                "chat_messages",
                "claim_submissions",
                "claims",
                "policies",
                "claim_events",
                "review_requests",
                "review_decisions",
            }
        )


def test_fresh_session_table_has_no_summary_columns():
    with SessionLocal() as db:
        columns = inspect(db.get_bind()).get_columns("chat_sessions")
        assert {c["name"] for c in columns} == {"user_id", "session_id", "created_at"}


def test_claims_use_sqlite_after_initial_import(monkeypatch):
    from knowledge_hub.data import claim_and_policy_records as claims_data
    from knowledge_hub.data.database_models import Claim

    def unexpected_json_read(path):
        raise AssertionError(f"Unexpected file read: {path}")

    monkeypatch.setattr(claims_data, "load_json", unexpected_json_read)
    with SessionLocal.begin() as db:
        db.get(Claim, "CLM-1001").reported_description = "Updated in SQLite"

    claims_data.initialize_data()
    assert len(claims_data.list_policy_numbers()) == 10
    assert claims_data.get_policy("POLICY-5002")["document_id"] == "POL-002"
    assert len(claims_data.get_all_claims()) == 10
    assert claims_data.get_claim("CLM-1001")["reported_description"] == "Updated in SQLite"
    assert claims_data.get_all_claims("customer-1001") == []
    assert claims_data.get_claim("CLM-1001", "customer-1001") is None
