import pytest

from knowledge_hub.claims import assessment_agents, assessment_nodes
from knowledge_hub.claims.assessment_graph import build_assessment_graph
from knowledge_hub.data.claims_data import get_claim
from knowledge_hub.data.reviews import review_audit


def test_policy_agent_keeps_python_coverage_and_marks_missing_gemini_advisory(monkeypatch):
    claim = get_claim("CLM-1001")
    pages = [{"document_id": "POL-001", "section": 1, "text": "Accidental damage wording."}]
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setattr(assessment_agents, "search_synthetic_pack", lambda *args, **kwargs: pages)

    result = assessment_agents.policy_agent({"claim": claim})

    assert result["ok"] is True
    assert result["coverage_result"]
    advisory = assessment_agents.policy_advisory(claim)
    assert advisory["status"] == "not_configured"
    assert advisory["sources"] == [
        {"document_id": "POL-001", "section": 1}
    ]


def test_policy_text_agent_returns_a_structured_grounded_match(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    seen = {}

    class FakeModel:
        def __init__(self, **kwargs):
            seen["timeout"] = kwargs["timeout"]

        def with_structured_output(self, schema):
            assert schema is assessment_agents.PolicyTextAssessment
            return self

        def invoke(self, messages):
            seen["messages"] = messages
            return assessment_agents.PolicyTextAssessment(
                match="consistent",
                explanation="The reported accidental damage matches this wording.",
                supporting_details=["sudden accidental event"],
                missing_or_conflicting_details=[],
            )

    monkeypatch.setattr(
        assessment_agents, "ChatGoogleGenerativeAI", FakeModel
    )
    result = assessment_agents.assess_policy_text(
        {
            "reported_description": "A sudden accident damaged the front bumper.",
            "damage_type": "front_bumper",
        },
        [{"document_id": "POL-001", "section": 2, "text": "Own damage from an accidental event."}],
    )

    assert "coverage result" not in seen["messages"][1].content.lower()
    assert seen["timeout"] >= 10
    assert result["status"] == "completed"
    assert result["match"] == "consistent"
    assert result["sources"] == [{"document_id": "POL-001", "section": 2}]
    assert "sudden accident damaged" in seen["messages"][1].content
    assert "Own damage from an accidental event" in seen["messages"][1].content
    assert "Do not make or change a coverage decision" in seen["messages"][0].content


def test_temporary_provider_failure_retries_once(monkeypatch):
    from unittest.mock import Mock

    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    failure = RuntimeError("Temporary service failure")
    failure.code = 503
    model = Mock()
    call = model.with_structured_output.return_value.invoke
    call.side_effect = [failure, {"match": "consistent", "explanation": "Collision damage."}]
    monkeypatch.setattr(assessment_agents, "ChatGoogleGenerativeAI", lambda **kwargs: model)
    monkeypatch.setattr(assessment_agents.time, "sleep", lambda _: None)
    pages = [{"document_id": "POL-001", "section": 1, "text": "Accidental damage."}]
    result = assessment_agents.assess_policy_text({}, pages)
    assert result["status"] == "completed"
    assert call.call_count == 2


@pytest.mark.parametrize("claim_id,match,route,phrase", [
    ("CLM-1004", "consistent", "human_review", "inspection"),
    ("CLM-1004", "conflict", "review_policy_conflict", "possible conflict"),
    ("CLM-1004", "unclear", "verify_policy_wording", "full policy wording"),
    ("CLM-1003", "conflict", "request_more_information", "close up damage photos"),
    ("CLM-1005", "unclear", "human_review", "current policy schedule"),
])
def test_policy_guidance_preserves_coverage_and_human_review(monkeypatch, claim_id, match, route, phrase):
    monkeypatch.setattr(assessment_nodes, "policy_advisory", lambda claim: {
        "status": "completed", "match": match,
    })
    state = build_assessment_graph().invoke(
        {"claim_id": claim_id, "execution_id": "advisory-test"},
        {"configurable": {"thread_id": "advisory-test"}},
    )
    report = state["report"]
    assert state["__interrupt__"] and state["status"] == "awaiting_review"
    assert report["recommendation"] == route
    assert phrase in report["suggested_action"]
    assert report["coverage_result"] == ("not_covered" if claim_id == "CLM-1005" else "needs_review")
    if match != "consistent":
        assert "approve progression" not in report["suggested_action"]
        assert ("possible conflict" if match == "conflict" else "full policy wording") in report["suggested_action"]
    audit = review_audit(state["review_request"]["review_id"])
    assert audit["request"]["recommendation"] == route
    assert audit["request"]["report"] == report
    assert not audit["decisions"]
