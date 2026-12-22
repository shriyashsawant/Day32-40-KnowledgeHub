from langgraph.types import Command

from knowledge_hub.claims.assessment_graph import build_assessment_graph
from knowledge_hub.claims.assessment_nodes import route_claim
from knowledge_hub.claims.estimates import calculate_estimate
from knowledge_hub.claims.claims_service import lookup_policy_coverage
from knowledge_hub.data.claims_data import get_claim, load_json


def test_assessment_graph_pauses_and_resumes_with_override():
    graph = build_assessment_graph()
    config = {"configurable": {"thread_id": "test-run"}}
    paused = graph.invoke({"claim_id": "CLM-1004", "execution_id": "test-run"}, config)
    assert paused["__interrupt__"]
    result = graph.invoke(Command(resume={
        "decision": "override",
        "reviewer_id": "reviewer-test",
        "reason": "Request closer vehicle inspection.",
        "new_recommendation": "Proceed after inspection",
    }), config)
    assert result["report"]["claim_id"] == "CLM-1004"
    assert result["report"]["coverage_result"] == "needs_review"
    assert result["report"]["policy_assessment"]["status"] == "not_configured"
    assert result["report"]["citations"]
    assert result["report"]["estimate"]["total"] > 0
    assert result["reviewer_decision"]["original_request"]["recommendation"] == "human_review"
    assert result["reviewer_decision"]["decision"] == "override"
    assert result["audit"]["decisions"][0]["reviewer_id"] == "reviewer-test"


def test_sqlite_checkpoint_can_resume_after_rebuilding_the_graph(tmp_path):
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver

    checkpoint_path = tmp_path / "assessment-checkpoints.sqlite"
    config = {"configurable": {"thread_id": "restartable-assessment"}}
    first_saver = SqliteSaver(sqlite3.connect(checkpoint_path, check_same_thread=False))
    first_graph = build_assessment_graph(checkpointer=first_saver)

    paused = first_graph.invoke(
        {"claim_id": "CLM-1004", "execution_id": "restartable-assessment"}, config
    )
    assert paused.get("__interrupt__")

    second_saver = SqliteSaver(sqlite3.connect(checkpoint_path, check_same_thread=False))
    restarted_graph = build_assessment_graph(checkpointer=second_saver)
    saved = restarted_graph.get_state(config)
    assert saved.next
    assert saved.values["report"]["claim_id"] == "CLM-1004"

    completed = restarted_graph.invoke(Command(resume={
        "decision": "approve",
        "reviewer_id": "reviewer-restarted",
        "reason": "The preliminary checks and citations were reviewed.",
    }), config)
    assert completed["status"] == "approved_for_progression"


def test_unknown_claim_stops_before_review():
    graph = build_assessment_graph()
    result = graph.invoke(
        {"claim_id": "CLM-9999", "execution_id": "unknown-run"},
        {"configurable": {"thread_id": "unknown-run"}},
    )
    assert not result.get("__interrupt__")
    assert result["status"] == "failed"
    assert "review_request" not in result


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

    monkeypatch.setattr("knowledge_hub.api.cases.graph", build_assessment_graph())
    client = TestClient(api.app)
    officer_headers = {"Authorization": "Bearer " + client.post(
        "/auth/login", json={"username": "officer", "password": "officer"}
    ).json()["access_token"]}
    reviewer_headers = {"Authorization": "Bearer " + client.post(
        "/auth/login", json={"username": "reviewer", "password": "reviewer"}
    ).json()["access_token"]}
    started = client.post(
        "/claims/CLM-1004/preliminary-assessment", json={"execution_id": "api-test-run"},
        headers=officer_headers,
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
        headers=reviewer_headers,
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "overridden_for_progression"
    audit = client.get("/cases/CLM-1004/audit", headers=reviewer_headers)
    assert audit.status_code == 200
    assert audit.json()["reviews"][0]["decisions"][0]["reviewer_id"] == "reviewer"
    assert audit.json()["reviews"][0]["request"]["report"]["claim_id"] == "CLM-1004"


def test_chat_api_greeting_uses_agent(monkeypatch):
    from unittest.mock import Mock

    from fastapi.testclient import TestClient
    from langchain_core.messages import AIMessage

    from knowledge_hub.api.api import app

    model = Mock()
    model.bind_tools.return_value.invoke.return_value = AIMessage(content="Hello from Gemini")
    monkeypatch.setattr("knowledge_hub.chat.chat_agent.ChatGoogleGenerativeAI", lambda **kwargs: model)
    client = TestClient(app)
    access_token = client.post("/auth/login", json={"username": "officer", "password": "officer"}).json()["access_token"]
    response = client.post("/chat", json={"question": "hi", "role": "claims_officer"},
                           headers={"Authorization": f"Bearer {access_token}"})
    assert response.status_code == 200
    assert response.json()["route"] == "tool_agent"
    assert "Hello" in response.json()["answer"]


def test_chat_api_rejects_removed_persona_aliases():
    from fastapi.testclient import TestClient

    from knowledge_hub.api.api import app

    client = TestClient(app)
    access_token = client.post("/auth/login", json={"username": "officer", "password": "officer"}).json()["access_token"]
    response = client.post("/chat", json={"question": "policy wording?", "role": "auditor"},
                           headers={"Authorization": f"Bearer {access_token}"})
    assert response.status_code == 422


def test_api_routers_keep_the_public_paths():
    from knowledge_hub.api import app

    paths = app.openapi()["paths"]
    assert {(method, path) for path, methods in paths.items() for method in methods} == {
        ("get", "/health"),
        ("post", "/auth/login"),
        ("get", "/auth/me"),
        ("get", "/auth/customer-profiles"),
        ("get", "/dashboard"),
        ("get", "/intake/options"),
        ("get", "/submissions"),
        ("get", "/policies/{policy_number}/check"),
        ("get", "/claims/records"),
        ("get", "/claims/{claim_id}/record"),
        ("get", "/reviews/pending"),
        ("get", "/timeline"),
        ("get", "/chat/sessions"),
        ("get", "/chat/sessions/{session_id}/messages"),
        ("get", "/cases/reviewed-claims"),
        ("post", "/submissions"),
        ("post", "/submissions/{submission_id}/register"),
        ("post", "/submissions/{submission_id}/hold"),
        ("post", "/claims/{claim_id}/customer-response"),
        ("post", "/chat"),
        ("post", "/knowledge/search"),
        ("post", "/claims/{claim_id}/preliminary-assessment"),
        ("post", "/reviews/{review_id}/decision"),
        ("get", "/cases/{claim_id}/audit"),
    }


def test_parallel_assessment_repeats_without_model_or_network(monkeypatch):
    import socket

    def reject_network(*args, **kwargs):
        raise AssertionError("Assessment must stay offline")

    monkeypatch.setenv("GOOGLE_API_KEY", "unused-test-key")
    monkeypatch.setattr(socket.socket, "connect", reject_network)
    graph = build_assessment_graph()
    reports = []
    for thread in ("parallel-1", "parallel-2"):
        config = {"configurable": {"thread_id": thread}}
        state = graph.invoke({"claim_id": "CLM-1001", "execution_id": thread}, config)
        steps = list(graph.get_state_history(config))
        assert any(set(step.next) == {"policy_agent", "evidence_agent", "estimate_agent"}
                   for step in steps)
        assert sum(step.next == ("prepare_report",) for step in steps) == 1
        assert state["__interrupt__"]
        assert state["report"]["citations"]
        assert state["report"]["estimate"]["total"] == 10089
        assert [item["event"] for item in state["events"]] == [
            "claim_loaded", "policy_checked", "evidence_retrieved",
            "estimate_calculated", "specialists_completed", "review_required",
        ]
        reports.append(state["report"])
    assert reports[0] == reports[1]


def test_swagger_serves_its_own_assets_and_schema():
    from fastapi.testclient import TestClient
    from knowledge_hub.api import app

    client = TestClient(app)
    for path in ("/", "/swagger", "/docs"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.url.path == "/docs"
        assert "/openapi.json" in response.text
        for filename in ("swagger-ui-bundle.js", "swagger-ui.css"):
            asset = "/static-offline-docs/" + filename
            assert asset in response.text
            assert client.get(asset).is_success
    assert "/auth/login" in client.get("/openapi.json").json()["paths"]


def test_reviewer_can_refresh_failed_comparison_without_altering_checkpoint(monkeypatch):
    from fastapi.testclient import TestClient
    from knowledge_hub.api import app, cases
    from knowledge_hub.claims import assessment_nodes

    monkeypatch.setattr(cases, "graph", build_assessment_graph())
    monkeypatch.setattr(assessment_nodes, "policy_advisory", lambda *_: {"status": "unavailable"})
    client = TestClient(app)

    def headers(name):
        login = client.post("/auth/login", json={"username": name, "password": name})
        return {"Authorization": "Bearer " + login.json()["access_token"]}

    path = "/claims/CLM-1004/preliminary-assessment"
    original = client.post(path, headers=headers("officer"), json={}).json()
    action = original["report"]["suggested_action"]
    assert "inspection" in action and "whether a police report is required" in action
    assert "Request more information" not in action
    reviewer = headers("reviewer")
    payload = {"pending_review_id": original["review_request"]["review_id"]}
    monkeypatch.setattr(cases, "policy_advisory", lambda *_: {"status": "completed", "match": "conflict"})
    result = client.post(path, headers=reviewer, json={**payload, "retry_policy_advisory": True}).json()
    assert result["execution_id"] == original["execution_id"]
    assert result["report"]["policy_assessment"]["status"] == "completed"
    assert result["report"]["advisory_refreshed"]
    assert result["report"]["recommendation"] == "review_policy_conflict"
    assert "possible conflict" in result["report"]["suggested_action"]
    assert "approve progression" not in result["report"]["suggested_action"]
    assert result["review_request"] == original["review_request"]
    assert client.post(path, headers=reviewer, json=payload).json()["report"] == original["report"]


def test_missing_photos_lead_to_a_specific_request():
    graph = build_assessment_graph()
    result = graph.invoke(
        {"claim_id": "CLM-1003", "execution_id": "missing-photo"},
        {"configurable": {"thread_id": "missing-photo"}},
    )
    assert "close up damage photos" in result["report"]["suggested_action"]
