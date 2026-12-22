import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from knowledge_hub.data.dashboard import dashboard_records
from knowledge_hub.api import api, cases
from knowledge_hub.chat import chat_agent
from knowledge_hub.claims.assessment_graph import build_assessment_graph
from knowledge_hub.data.chat_history import load_messages
from knowledge_hub.data.claim_intake import register_submission, submit_claim
from knowledge_hub.data.claim_timeline import customer_response, timeline
from knowledge_hub.data.reviews import create_review_request, record_review_decision
from conftest import logged_in_app


def test_followup_and_confirmed_reassessment(monkeypatch):
    monkeypatch.setattr(cases, "graph", build_assessment_graph())
    client = TestClient(api.app)
    token = client.post("/auth/login", json={"username": "officer", "password": "officer"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    from frontend.ui import client as ui_client
    customer_token = client.post(
        "/auth/login", json={"username": "customer", "password": "customer"}
    ).json()["access_token"]
    monkeypatch.setattr(ui_client, "post", lambda path, data: client.post(
        path, json=data, headers={"Authorization": f"Bearer {customer_token}"}
    ).json())
    owner = "customer-1001"
    number = submit_claim(
        "POLICY-5004", "2026-10-18", "hatchback", "front_bumper", "moderate",
        "A bumper was damaged outside the house.", 28000,
        ["policy_schedule", "damage_photos"], customer_id=owner,
    )["id"]
    claim = register_submission(number, "Evidence checked.")["claim_id"]
    other = "customer-1002"
    assert not dashboard_records("customer", other)
    review = create_review_request("first", claim, "check", "inspect", [])["review_id"]
    record_review_decision(review, "request_more_information", "reviewer", "Internal comments",
                           missing_items=["Garage name"])
    with pytest.raises(ValueError):
        customer_response(claim, review, other, "Wrong person")
    with pytest.raises(ValueError):
        timeline(claim, customer_id=other)
    app = logged_in_app("customer")
    app.main.text_area[0].set_value("City Garage").run()
    app.main.button[-1].click().run()
    assert not app.exception
    events, latest = timeline(claim, customer_id=owner)
    assert latest == review
    assert "Internal comments" not in str(events)
    assert events[-1][1:] == ("Information received", "City Garage")
    assert dashboard_records("customer", owner)[0]["Status"] == "Information received"
    assert not dashboard_records("claims_reviewer", "")
    with pytest.raises(ValueError):
        customer_response(claim, review, owner, "Duplicate")
    path = f"/claims/{claim}/preliminary-assessment"
    assert client.post(path, json={}, headers=headers).status_code == 409
    assert client.post(path, json={"previous_review_id": review+1}, headers=headers).status_code == 409
    assert client.post(path, json={"previous_review_id": review}, headers=headers).status_code == 200
    assert dashboard_records("claims_reviewer", "")[0]["Claim"] == claim
    assert timeline(claim)[1] != review


def test_retry_keeps_one_question_and_reuses_completed_answer(monkeypatch):
    calls = []

    def answer(*args):
        calls.append(args)
        if len(calls) == 1:
            raise RuntimeError("Unavailable")
        return {"answer": "Done", "sources": [], "route": "tool_agent"}

    monkeypatch.setattr(chat_agent, "answer_chat", answer)
    args = ("Question", "claims_officer", None, "retry")
    with pytest.raises(RuntimeError):
        chat_agent.chat_turn(*args)
    for _ in range(2):
        assert chat_agent.chat_turn(*args, retry_from=0)["answer"] == "Done"
    assert len(calls) == 2
    assert [m["content"] for m in load_messages("retry")] == ["Question", "Done"]


def test_chat_retry_button_after_api_outage(monkeypatch):
    from frontend.ui import chat
    import urllib.error

    def offline(*args, **kwargs):
        raise urllib.error.URLError("refused")

    monkeypatch.setattr(urllib.request, "urlopen", offline)
    app = logged_in_app("claims_officer")
    app.sidebar.radio[0].set_value("Chat").run()
    app.main.button[0].click().run()
    assert "Cannot reach KnowledgeHub" in app.error[0].value
    assert app.main.button[-1].label == "Retry answer"

    def recovered(question, role, customer, session, retry):
        assert retry == 0
        from knowledge_hub.data.chat_history import save_message
        save_message(session, "user", question)
        save_message(session, "assistant", "Recovered")
        return {"answer": "Recovered"}

    monkeypatch.setattr(chat, "run_rag_agent", recovered)
    app.main.button[-1].click().run()
    assert not app.exception and not app.error
    assert "failed_chat" not in app.session_state
