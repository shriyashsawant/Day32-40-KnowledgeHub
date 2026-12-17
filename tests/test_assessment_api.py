"""Check the project phase end-to-end release flow against synthetic project fixtures."""

from knowledge_hub.claims.assessment import (
    build_assessment_graph,
    calculate_estimate,
    route_claim,
    run_release_demo,
)
from knowledge_hub.claims.claims_service import lookup_policy_coverage
from knowledge_hub.data.claims_data import get_claim, load_json


def test_assessment_graph_pauses_and_resumes_with_override():
    result = run_release_demo(
        "CLM-1004",
        {
            "decision": "override",
            "reviewer_id": "reviewer-test",
            "reason": "Request closer vehicle inspection.",
            "new_recommendation": "Proceed after inspection",
        },
        "test-run",
    )
    assert result["paused"] is True
    assert result["report"]["claim_id"] == "CLM-1004"
    assert result["report"]["coverage_result"] == "needs_review"
    assert result["report"]["citations"]
    assert result["report"]["estimate"]["total"] > 0
    assert result["reviewer_decision"]["original_request"]["recommendation"] == "human_review"
    assert result["reviewer_decision"]["decision"] == "override"
    assert result["audit"]["decisions"][0]["reviewer_id"] == "reviewer-test"


def test_unknown_claim_stops_before_review():
    result = run_release_demo(
        "CLM-9999",
        {
            "decision": "approve",
            "reviewer_id": "reviewer-test",
            "reason": "This sample reason is longer than ten.",
        },
        "unknown-run",
    )
    assert result["ok"] is False
    assert result["paused"] is False
    assert result["state"]["status"] == "failed"


def test_all_eight_synthetic_routes_match_dataset():
    scenarios = load_json("agent_scenarios/claim_workflow_scenarios.json")
    for scenario in scenarios:
        claim = get_claim(scenario["claim_id"])
        coverage = lookup_policy_coverage(
            claim["policy_number"], claim["incident_date"], claim["damage_type"]
        )
        assert route_claim(claim, coverage) == scenario["expected_route"]


def test_repair_estimate_is_deterministic():
    first = calculate_estimate("front_bumper", "hatchback", "moderate")
    second = calculate_estimate("front_bumper", "hatchback", "moderate")
    assert first["ok"] is True
    assert first["total"] == second["total"]
    assert first["currency"] == "INR"


def test_health_endpoint_reports_local_status():
    from knowledge_hub.api.api import health

    result = health()
    assert result.status == "ok"
    assert result.synthetic_dataset_available is True
    assert "GOOGLE_API_KEY" not in result.model_dump()


def test_local_api_pause_resume_and_case_audit(monkeypatch):
    from fastapi.testclient import TestClient

    from knowledge_hub import api

    monkeypatch.setattr("knowledge_hub.api.api.graph", build_assessment_graph())
    client = TestClient(api.app)
    started = client.post(
        "/claims/CLM-1004/preliminary-assessment", json={"execution_id": "api-test-run"}
    )
    assert started.status_code == 200
    payload = started.json()
    assert payload["paused_for_review"] is True
    review_id = payload["review_request"]["review_id"]
    decided = client.post(
        f"/reviews/{review_id}/decision",
        json={
            "execution_id": "api-test-run",
            "decision": "override",
            "reviewer_id": "reviewer-api",
            "reason": "Request close inspection.",
            "new_recommendation": "Proceed after inspection",
        },
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "overridden_for_progression"
    audit = client.get("/cases/CLM-1004/audit")
    assert audit.status_code == 200
    assert audit.json()["reviews"][0]["decisions"][0]["reviewer_id"] == "reviewer-api"


def test_chat_api_greeting_uses_agent(monkeypatch):
    from unittest.mock import Mock

    from fastapi.testclient import TestClient
    from langchain_core.messages import AIMessage

    from knowledge_hub.api.api import app

    model = Mock()
    model.bind_tools.return_value.invoke.return_value = AIMessage(content="Hello from Gemini")
    monkeypatch.setattr("knowledge_hub.chat.chat.ChatGoogleGenerativeAI", lambda **kwargs: model)
    response = TestClient(app).post("/chat", json={"question": "hi", "role": "claims_officer"})
    assert response.status_code == 200
    assert response.json()["route"] == "tool_agent"
    assert "Hello" in response.json()["answer"]


def test_chat_api_rejects_removed_persona_aliases():
    from fastapi.testclient import TestClient

    from knowledge_hub.api.api import app

    response = TestClient(app).post("/chat", json={"question": "policy wording?", "role": "auditor"})
    assert response.status_code == 422
