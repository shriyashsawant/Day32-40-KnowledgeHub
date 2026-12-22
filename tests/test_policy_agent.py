from knowledge_hub.claims import assessment_agents
from knowledge_hub.data.claims_data import get_claim


def test_policy_agent_keeps_python_coverage_and_marks_missing_gemini_advisory(monkeypatch):
    claim = get_claim("CLM-1001")
    pages = [{"document_id": "POL-001", "section": 1, "text": "Accidental damage wording."}]
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setattr(assessment_agents, "search_synthetic_pack", lambda *args, **kwargs: pages)

    result = assessment_agents.policy_agent({"claim": claim})

    assert result["ok"] is True
    assert result["coverage_result"]
    assert result["policy_assessment"]["status"] == "not_configured"
    assert result["policy_assessment"]["sources"] == [
        {"document_id": "POL-001", "section": 1}
    ]


def test_policy_text_agent_returns_a_structured_grounded_match(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    seen = {}

    class FakeModel:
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
        assessment_agents, "ChatGoogleGenerativeAI", lambda **kwargs: FakeModel()
    )
    result = assessment_agents.assess_policy_text(
        {
            "reported_description": "A sudden accident damaged the front bumper.",
            "damage_type": "front_bumper",
        },
        {"coverage_result": "needs_review"},
        [{"document_id": "POL-001", "section": 2, "text": "Own damage from an accidental event."}],
    )

    assert result["status"] == "completed"
    assert result["match"] == "consistent"
    assert result["sources"] == [{"document_id": "POL-001", "section": 2}]
    assert "sudden accident damaged" in seen["messages"][1].content
    assert "Own damage from an accidental event" in seen["messages"][1].content
    assert "Do not make or change a coverage decision" in seen["messages"][0].content
