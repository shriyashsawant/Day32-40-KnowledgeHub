import pytest

from knowledge_hub.data import claims_data
from backend.scripts.explain_claim import explain


@pytest.mark.parametrize("claim_id, rule, recommendation, detail", [
    ("CLM-1001", "OD-ACC-001", "human_review", "INR 10,089.00"),
    ("CLM-1003", "OD-ACC-001", "request_more_information", "close_up_damage_photos"),
    ("CLM-1005", "PERIOD-001", "human_review", "not_covered"),
])
def test_offline_walkthrough(claim_id, rule, recommendation, detail, capsys, monkeypatch):
    def reject_database(*args, **kwargs):
        raise AssertionError("The offline walkthrough must work before database setup")

    monkeypatch.setattr(claims_data, "SessionLocal", reject_database)
    claims = claims_data.load_json("structured_data/claims.json")
    explain(next(row for row in claims if row["claim_id"] == claim_id))
    output = capsys.readouterr().out
    assert rule in output
    assert detail in output
    assert f"Recommendation | {recommendation}" in output
    assert "p. 1" in output
