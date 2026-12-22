from types import SimpleNamespace

from knowledge_hub.api import cases
from knowledge_hub.data.reviews import create_review_request, review_audit_for_claim


def test_legacy_review_report_is_recovered_from_langgraph_checkpoint(monkeypatch):
    review = create_review_request(
        "assessment-CLM-1001-legacy-run",
        "CLM-1001",
        "human_review",
        "Original claim description.",
        ["POL-001:1"],
    )
    report = {
        "claim_id": "CLM-1001",
        "summary": "Original claim description.",
        "estimate": {"ok": True, "total": 1234},
    }

    class FakeGraph:
        def get_state(self, config):
            assert config["configurable"]["thread_id"] == "legacy-run"
            return SimpleNamespace(values={
                "review_request": {"review_id": review["review_id"]},
                "report": report,
            })

    monkeypatch.setattr(cases, "graph", FakeGraph())

    audit = cases.include_checkpoint_reports(review_audit_for_claim("CLM-1001"))

    assert audit["reviews"][0]["request"]["report"] == report
