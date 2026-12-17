import pytest
from fastapi.testclient import TestClient

from knowledge_hub.api.api import app
from knowledge_hub.api.chat import answer_chat
from knowledge_hub.api.direct import direct_answer


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Unexpected model or graph construction")

    monkeypatch.setattr("knowledge_hub.api.chat._build_chat_graph", unexpected)
    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI", unexpected)


@pytest.mark.parametrize("question,expected", [
    ("CLM-1001", "POLICY-5001"),
    ("Check coverage for CLM-1005", "PERIOD-001"),
    ("Is CLM-1001 covered?", "needs_review"),
    ("Estimate repair cost for CLM-1001", "10,089.00"),
    ("estimate front bumper for a hatchback", "29,500.00"),
    ("Missing evidence for CLM-1003", "close_up_damage_photos"),
    ("SHOW POLICY-5001", "comprehensive"),
    ("what are all the claims?", "CLM-1001"),
])
def test_repeatable_local_answers(question, expected):
    result = answer_chat(question)
    assert result == answer_chat(question)
    assert result["route"] == "local"
    assert expected in result["answer"]
    assert result["sources"]


@pytest.mark.parametrize("question", [
    "estimate CLM-1001", "coverage CLM-1001", "CLM-1001", "POLICY-5001"
])
def test_customer_cannot_read_seed_records(question):
    result = answer_chat(question, "customer", "unlinked-demo-customer")
    assert "No matching" in result["answer"]
    assert not result["sources"]


def test_complex_questions_fall_back():
    for question in ["compare CLM-1001 and CLM-1002", "what about it?", "explain the exclusions"]:
        assert direct_answer(question, "claims_officer", None) is None


def test_summary_threshold_needs_no_model(monkeypatch):
    saved = []
    context = {"summary": "", "messages": [], "unsummarized": [
        {"id": i, "content": f"CLM-{1000+i}"} for i in range(1, 21)
    ]}
    monkeypatch.setattr("knowledge_hub.api.api.chat_context", lambda session: context)
    monkeypatch.setattr("knowledge_hub.api.api.save_summary", lambda *args: saved.append(args))
    response = TestClient(app).post("/chat", json={
        "question": "coverage CLM-1001", "role": "claims_officer", "session_id": "demo"
    })
    assert response.json()["route"] == "local"
    assert saved[0][2] == 20
    assert "CLM-1020" in saved[0][1]


def test_keyword_search_returns_only_visible_pdf_excerpts():
    result = answer_chat("search accident photographs", "customer", "customer-1001")
    assert result["route"] == "local"
    assert "SOP-002" in result["answer"]
    assert all(item["source"].startswith(("SOP-", "POL-")) for item in result["sources"])
