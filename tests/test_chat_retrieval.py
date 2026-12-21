"""Run a chat turn through the graph, a temporary Chroma index and SQL history."""

from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.messages import AIMessage, ToolMessage

from knowledge_hub.api import app
from knowledge_hub.chat.chat_tools import build_tools
from knowledge_hub.data.chat_history import load_messages
from knowledge_hub.ingest import vector_store
from backend.scripts import ingest_claims_pack


@pytest.fixture
def claims_index(tmp_path, monkeypatch):
    embeddings = DeterministicFakeEmbedding(size=16)
    monkeypatch.setattr(vector_store, "CHROMA_PATH", tmp_path / "index")
    monkeypatch.setattr(vector_store, "make_embeddings", lambda: embeddings)
    monkeypatch.setattr(ingest_claims_pack, "make_embeddings", lambda: embeddings)
    ingest_claims_pack.main()


def test_compare_policies_without_claim_id(claims_index):
    tools = {tool.name: tool for tool in build_tools("customer", "customer-1001")}
    response = tools["search_policy_documents"].invoke({
        "query": "which policy covert car damage", "compare_policies": True
    })
    assert sorted(page["document_id"] for page in response["results"]) == ["POL-001", "POL-002"]


def test_claim_coverage_returns_only_the_matching_wording():
    tools = {tool.name: tool for tool in build_tools("claims_officer", None)}
    result = tools["check_claim_coverage"].invoke({"claim_id": "CLM-1002"})
    assert result["coverage"]["rule_ids"] == ["TP-OWN-001"]
    assert [page["document_id"] for page in result["results"]] == ["POL-002"]


def test_chat_search_uses_real_index_and_saves_citations(claims_index, monkeypatch):
    model = Mock()
    invoke = model.bind_tools.return_value.invoke
    invoke.side_effect = [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "search_policy_documents",
                    "args": {"query": "accident photographs of damage"},
                    "id": "search-1",
                }
            ],
        ),
        AIMessage(content="Review the evidence checklist."),
    ]
    monkeypatch.setattr("knowledge_hub.chat.chat_agent.ChatGoogleGenerativeAI", lambda **kwargs: model)
    client = TestClient(app)
    token = client.post("/auth/login", json={"username": "customer", "password": "customer"}).json()["access_token"]
    response = client.post(
        "/chat",
        json={
            "role": "customer",
            "customer_id": "customer-1001",
            "question": "What photos do I need?",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.is_success
    result = response.json()
    assert isinstance(invoke.call_args.args[0][-1], ToolMessage)
    assert result["sources"]
    assert all(ref["source"].startswith(("POL-", "SOP-")) for ref in result["sources"])
    rows = load_messages(result["session_id"])
    assert [row["role"] for row in rows] == ["user", "assistant"]
    assert rows[-1]["sources"] == result["sources"]
