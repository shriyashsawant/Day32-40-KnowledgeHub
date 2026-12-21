"""Exercise parallel retries and partial reports without external services."""

from threading import Event
from unittest.mock import Mock

import pytest
from langgraph.types import Command

from knowledge_hub.claims import assessment_graph as assessment, assessment_nodes
from knowledge_hub.data.claim_and_policy_records import get_claim
from knowledge_hub.data.review_records import pending_reviews

CONFIG = {"configurable": {"thread_id": "failure-test"}}


@pytest.fixture(autouse=True)
def local_evidence(monkeypatch):
    evidence = Mock(return_value={"ok": True, "citations": [{"document_id": "POL-001", "section": 1}]})
    monkeypatch.setattr(assessment, "evidence_agent", evidence)
    return evidence


def run(graph):
    state = graph.invoke({"claim_id": "CLM-1001", "execution_id": "failure-test"}, CONFIG)
    assert state["__interrupt__"]
    assert pending_reviews() == {"CLM-1001": state["review_request"]["review_id"]}
    return state


@pytest.mark.parametrize("value", [None, "", "  "])
def test_missing_severity_keeps_other_checks(monkeypatch, value):
    claim = get_claim("CLM-1001")
    claim["severity"] = value
    monkeypatch.setattr(assessment_nodes, "get_claim_details", lambda _: {"ok": True, "claim": claim})
    state = run(assessment.build_assessment_graph())
    report = state["report"]
    assert report["status"] == "incomplete"
    assert report["recommendation"] == "request_more_information"
    assert "severity" in report["missing_information"]
    assert report["attempts"] == {"policy": 1, "estimate": 0, "evidence": 1}
    assert report["citations"] and "total" not in report["estimate"]
    assert "estimate_calculated" not in [item["event"] for item in state["events"]]


def test_missing_shared_input_skips_all_checks(monkeypatch):
    claim = get_claim("CLM-1001")
    del claim["damage_type"]
    monkeypatch.setattr(assessment_nodes, "get_claim_details", lambda _: {"ok": True, "claim": claim})
    report = run(assessment.build_assessment_graph())["report"]
    assert report["missing_information"].count("damage_type") == 1
    assert set(report["attempts"].values()) == {0}


def test_retry_only_failed_branch(monkeypatch, local_evidence):
    estimate = Mock(side_effect=[ConnectionError(), TimeoutError(), {"ok": True, "total": 10089}])
    monkeypatch.setattr(assessment, "estimate_agent", estimate)
    graph = assessment.build_assessment_graph()
    report = run(graph)["report"]
    assert report["attempts"] == {"policy": 1, "evidence": 1, "estimate": 3}
    assert report["status"] == "preliminary_only"
    assert local_evidence.call_count == 1
    assert sum(step.next == ("estimate_agent",) for step in graph.get_state_history(CONFIG)) == 2


def test_permanent_and_exhausted_failures_still_allow_human_review(monkeypatch):
    monkeypatch.setattr(assessment, "policy_agent", Mock(side_effect=ConnectionError()))
    monkeypatch.setattr(assessment, "estimate_agent", Mock(side_effect=FileNotFoundError()))
    graph = assessment.build_assessment_graph()
    state = run(graph)
    assert state["report"]["attempts"] == {"policy": 3, "evidence": 1, "estimate": 1}
    assert state["report"]["status"] == "incomplete"
    assert state["report"]["coverage_result"] == "unavailable"
    assert state["report"]["citations"]
    decision = {"decision": "request_more_information", "reviewer_id": "reviewer",
                "reason": "Need manual repair quote.", "missing_items": ["quote"]}
    final = graph.invoke(Command(resume=decision), CONFIG)
    assert final["status"] == "more_information_requested"
    assert len(final["audit"]["decisions"]) == 1


def test_hung_agent_cannot_block_report(monkeypatch):
    release = Event()
    slow = Mock(side_effect=lambda state: release.wait(5))
    monkeypatch.setattr(assessment, "estimate_agent", slow)
    try:
        report = run(assessment.build_assessment_graph(timeout=0.1, max_retries=1))["report"]
        assert report["issues"]["estimate_agent"] == "Check timed out."
        assert slow.call_count == 2
        assert report["attempts"]["policy"] == 1
    finally:
        release.set()


def test_invalid_estimate_is_visible_in_reviewer_screen(monkeypatch):
    from fastapi.testclient import TestClient
    from streamlit.testing.v1 import AppTest

    from frontend.ui import review_queue as review
    from knowledge_hub.api import api, claim_routes as cases
    from conftest import logged_in_app

    monkeypatch.setattr(assessment, "estimate_agent", Mock(return_value={"ok": True}))
    monkeypatch.setattr(cases, "graph", assessment.build_assessment_graph())
    client = TestClient(api.app)
    officer_token = client.post("/auth/login", json={"username": "officer", "password": "officer"}).json()["access_token"]
    reviewer_token = client.post("/auth/login", json={"username": "reviewer", "password": "reviewer"}).json()["access_token"]
    monkeypatch.setattr(review, "post", lambda path, data: client.post(
        path, json=data, headers={"Authorization": f"Bearer {reviewer_token}"}
    ).json())
    client.post("/claims/CLM-1001/preliminary-assessment", json={},
                headers={"Authorization": f"Bearer {officer_token}"}).raise_for_status()
    app = logged_in_app("claims_reviewer")
    app.sidebar.radio[0].set_value("Review").run()
    app.main.button[0].click().run()
    assert not app.exception
    assert "Incomplete assessment" in app.main.warning[0].value
    assert any("Estimate Agent: Check unavailable" in item.value for item in app.main.markdown)
    assert not any("Estimate total" in item.value for item in app.main.markdown)
