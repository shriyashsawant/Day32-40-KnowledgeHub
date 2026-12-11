"""Check the project phase end-to-end release flow against synthetic project fixtures."""

# Import pytest for the isolated review database used by the graph test.
import pytest
# Import the fictional data pack's structured scenario records.
from knowledge_hub.data.claims_data import get_claim, load_json
# Import deterministic policy lookup used by the route contract tests.
from knowledge_hub.claims.claims_service import lookup_policy_coverage
# Import estimate and route functions plus the resumable assessment runner.
from knowledge_hub.claims.assessment import calculate_estimate, route_claim, run_release_demo
# Import the review ledger module so its path can be isolated in a temp folder.
from knowledge_hub.retrieve import reliability


# Confirm the integrated review graph pauses, resumes and retains its audit.
def test_assessment_graph_pauses_and_resumes_with_override(tmp_path, monkeypatch):
    # Keep this workflow's review records out of the developer's local database.
    monkeypatch.setattr(reliability, "REVIEW_DB", tmp_path / "reviews.sqlite")
    # Run the main sample claim and choose a review override with a reason.
    result = run_release_demo("CLM-1004", {"decision": "override", "reviewer_id": "reviewer-test", "reason": "Request closer vehicle inspection.", "new_recommendation": "Proceed after inspection"}, "test-run")
    # Confirm the graph stopped at an interrupt before it resumed.
    assert result["paused"] is True
    # Confirm the final report includes claim, coverage, citations and estimate.
    assert result["report"]["claim_id"] == "CLM-1004"
    assert result["report"]["coverage_result"] == "needs_review"
    assert result["report"]["citations"]
    assert result["report"]["estimate"]["total"] > 0
    # Confirm the original recommendation remains separate from the override.
    assert result["reviewer_decision"]["original_request"]["recommendation"] == "human_review"
    assert result["reviewer_decision"]["decision"] == "override"
    assert result["audit"]["decisions"][0]["reviewer_id"] == "reviewer-test"


# Confirm an unknown claim stops before any review request is made.
def test_unknown_claim_stops_before_review(tmp_path, monkeypatch):
    # Use a disposable local ledger for the negative case.
    monkeypatch.setattr(reliability, "REVIEW_DB", tmp_path / "reviews.sqlite")
    # Invoke the release graph with an identifier absent from the dataset.
    result = run_release_demo("CLM-9999", {"decision": "approve", "reviewer_id": "reviewer-test", "reason": "This sample reason is longer than ten."}, "unknown-run")
    # Check the controlled end state rather than an invented report.
    assert result["ok"] is False
    assert result["paused"] is False
    assert result["state"]["status"] == "failed"


# Confirm routing matches all eight synthetic scenario expectations.
def test_all_eight_synthetic_routes_match_dataset():
    # Read the scenario fixture used for the incremental project.
    scenarios = load_json("agent_scenarios/claim_workflow_scenarios.json")
    # Compare actual policy and evidence routing with each expected route.
    for scenario in scenarios:
        # Read the linked synthetic claim.
        claim = get_claim(scenario["claim_id"])
        # Apply the deterministic policy rule set on fixture fields.
        coverage = lookup_policy_coverage(claim["policy_number"], claim["incident_date"], claim["damage_type"])
        # Confirm route decisions are derived from facts, not the label itself.
        assert route_claim(claim, coverage) == scenario["expected_route"]


# Confirm identical synthetic rate card inputs always return the same total.
def test_repair_estimate_is_deterministic():
    # Run one moderate hatchback front-bumper estimate twice.
    first = calculate_estimate("front_bumper", "hatchback", "moderate")
    second = calculate_estimate("front_bumper", "hatchback", "moderate")
    # Check the sample rate card and deterministic arithmetic result.
    assert first["ok"] is True
    assert first["total"] == second["total"]
    assert first["currency"] == "INR"


# Confirm the health endpoint has no model or Chroma startup dependency.
def test_health_endpoint_reports_local_status():
    # Import the lightweight app and its health route directly.
    from knowledge_hub.api.api import health
    # Return a safe liveness dictionary with no secret fields.
    result = health()
    assert result["status"] == "ok"
    assert result["synthetic_dataset_available"] is True
    assert "GOOGLE_API_KEY" not in result


# Confirm the local API exposes the human pause, resume, and audit endpoints.
def test_local_api_pause_resume_and_case_audit(tmp_path, monkeypatch):
    # Import the app and review database module used by API handlers.
    from fastapi.testclient import TestClient
    from knowledge_hub import api
    # Keep API decisions isolated from the real local review ledger.
    monkeypatch.setattr(reliability, "REVIEW_DB", tmp_path / "api-reviews.sqlite")
    # Use the API through its in-process test client without opening a port.
    client = TestClient(api.app)
    # Start the assessment and confirm the response is paused for review.
    started = client.post("/claims/CLM-1004/preliminary-assessment", json={"execution_id": "api-test-run"})
    assert started.status_code == 200
    payload = started.json()
    assert payload["paused_for_review"] is True
    # Resume with a typed override and a replacement recommendation.
    review_id = payload["review_request"]["review_id"]
    decided = client.post(f"/reviews/{review_id}/decision", json={"execution_id": "api-test-run", "decision": "override", "reviewer_id": "reviewer-api", "reason": "Request close inspection.", "new_recommendation": "Proceed after inspection"})
    assert decided.status_code == 200
    assert decided.json()["status"] == "overridden_for_progression"
    # Read the case audit timeline through the public endpoint.
    audit = client.get("/cases/CLM-1004/audit")
    assert audit.status_code == 200
    assert audit.json()["reviews"][0]["decisions"][0]["reviewer_id"] == "reviewer-api"


def test_chat_api_uses_deterministic_graph_for_greeting(monkeypatch):
    from langchain_core.messages import AIMessage
    from fastapi.testclient import TestClient
    from knowledge_hub.api.api import app
    from knowledge_hub.api.chat_graph import RequestPlan

    class FakeModel:
        def with_structured_output(self, schema):
            self.extracting = True
            return self

        def invoke(self, messages):
            if getattr(self, "extracting", False):
                return RequestPlan()
            return AIMessage(content="Hello! How can I help?")

    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI", lambda **kwargs: FakeModel())
    response = TestClient(app).post("/chat", json={"question": "hi", "role": "claims_officer"})
    assert response.status_code == 200
    assert response.json()["route"] == "deterministic_workflow"
    assert "Hello" in response.json()["answer"]


def test_chat_api_rejects_removed_persona_aliases():
    from fastapi.testclient import TestClient
    from knowledge_hub.api.api import app

    response = TestClient(app).post(
        "/chat", json={"question": "policy wording?", "role": "auditor"}
    )
    assert response.status_code == 422
