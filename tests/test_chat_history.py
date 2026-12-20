from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from knowledge_hub.api import app
from knowledge_hub.chat.chat_tools import build_tools
from knowledge_hub.data import chat_history


def auth_headers(role="claims_officer"):
    username = {"claims_officer": "officer", "claims_reviewer": "reviewer", "customer": "customer"}[role]
    client = TestClient(app)
    token = client.post("/auth/login", json={"username": username, "password": username}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    "question",
    [
        "Hi",
        "CLM-1001",
        "coverage CLM-1001",
        "estimate CLM-1001",
        "list claims",
        "show POLICY-5001",
        "search accident photographs",
        "What about next month?",
    ],
)
def test_all_questions_reach_gemini_and_are_saved_once(question, monkeypatch):
    model = Mock()
    model.bind_tools.return_value.invoke.return_value = AIMessage(content="Model reply")
    monkeypatch.setattr("knowledge_hub.chat.chat_agent.ChatGoogleGenerativeAI", lambda **kwargs: model)
    response = TestClient(app).post("/chat", json={"question": question}, headers=auth_headers())
    assert response.status_code == 200
    assert response.json()["route"] == "tool_agent"
    model.bind_tools.return_value.invoke.assert_called_once()
    rows = chat_history.load_messages(response.json()["session_id"])
    assert [r["content"] for r in rows] == [question, "Model reply"]


def test_full_history_including_repeated_question(monkeypatch):
    model = Mock()
    model.bind_tools.return_value.invoke.return_value = AIMessage(content="Reply")
    monkeypatch.setattr("knowledge_hub.chat.chat_agent.ChatGoogleGenerativeAI", lambda **kwargs: model)
    client = TestClient(app)
    for i in range(13):
        assert client.post("/chat", json={"session_id": "thread", "question": "again"},
                           headers=auth_headers()).is_success
    messages = model.bind_tools.return_value.invoke.call_args.args[0]
    assert [m.content for m in messages[1:]] == ["again", "Reply"] * 12 + ["again"]
    assert len(chat_history.load_messages("thread")) == 26


def test_wrong_persona_cannot_reuse_chat_session():
    chat_history.save_session("private", "customer-1001")
    response = TestClient(app).post("/chat", json={"question": "hi", "session_id": "private"},
                                    headers=auth_headers("customer"))
    assert response.status_code == 403
    assert chat_history.load_messages("private") == []


@pytest.mark.parametrize(
    "name, arguments",
    [
        ("lookup_claims", {"claim_id": "CLM-1001"}),
        ("lookup_policy", {"policy_number": "POLICY-5001"}),
        ("check_claim_coverage", {"claim_id": "CLM-1001"}),
        ("estimate_repair_cost", {"claim_id": "CLM-1001"}),
    ],
)
def test_customer_tools_enforce_access_even_when_model_requests_seed_records(name, arguments):
    tools = {tool.name: tool for tool in build_tools("customer", "customer-1001")}
    assert "customer_id" not in tools[name].args
    assert tools[name].invoke(arguments)["ok"] is False


def test_unowned_legacy_messages_cannot_be_claimed_by_a_new_session():
    chat_history.save_message("old", "user", "previous message")
    with pytest.raises(PermissionError):
        chat_history.save_session("old", "customer-1001")
    assert len(chat_history.load_messages("old")) == 1
