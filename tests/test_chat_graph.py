"""Tests for the bind-tools LangGraph chat agent and deterministic functions."""

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from knowledge_hub.chat.chat_agent import _content_as_text, answer_chat
from knowledge_hub.chat.chat_graph import build_chat_graph
from knowledge_hub.chat.chat_tools import (
    _claim_lookup,
    _coverage_check,
    _policy_lookup,
    _rate_card_estimate,
    build_tools,
)
from knowledge_hub.config.settings import SQLITE_DB_PATH
from knowledge_hub.ingest.chunking import recursive_chunks
from backend.scripts.ingest_claims_pack import load_claims_pdfs


def test_chat_graph_is_a_single_agent_tools_loop_with_message_reducer():
    graph = build_chat_graph(None, build_tools("claims_officer", None))
    assert {"agent", "tools"}.issubset(set(graph.get_graph().nodes))
    assert {tool.name for tool in build_tools("claims_officer", None)} == {
        "search_policy_documents",
        "lookup_claims",
        "lookup_policy",
        "check_claim_coverage",
        "estimate_repair_cost",
    }


def test_agent_binds_tools_executes_lookup_and_writes_reply(monkeypatch):
    model_calls = []

    class FakeModel:
        def bind_tools(self, tools):
            self.tools = tools
            return self

        def invoke(self, messages):
            model_calls.append(messages)
            if not any(isinstance(message, ToolMessage) for message in messages):
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "lookup_claims",
                            "args": {"damage_type": "fire damage"},
                            "id": "call-1",
                            "type": "tool_call",
                        }
                    ],
                )
            return AIMessage(content="The fire-damage sample claim uses POLICY-5010.")

    monkeypatch.setattr("knowledge_hub.chat.chat_agent.ChatGoogleGenerativeAI", lambda **kwargs: FakeModel())
    result = answer_chat("what policy is linked to fire damage?")

    assert len(model_calls) == 2
    assert "POLICY-5010" in result["answer"]
    assert {"source": SQLITE_DB_PATH.name, "page": "CLM-1010"} in result["sources"]


def test_agent_includes_conversation_after_system_prompt(monkeypatch):
    seen = {}

    class FakeModel:
        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            seen["messages"] = messages
            return AIMessage(content="The estimate uses moderate severity.")

    monkeypatch.setattr("knowledge_hub.chat.chat_agent.ChatGoogleGenerativeAI", lambda **kwargs: FakeModel())
    answer_chat(
        "how much?",
        history=[{"role": "user", "content": "my bumper is damaged"}],
    )

    assert isinstance(seen["messages"][0], SystemMessage)
    assert "claims_officer" in seen["messages"][0].content
    assert any(
        isinstance(message, HumanMessage) and message.content == "my bumper is damaged"
        for message in seen["messages"]
    )


def test_claim_lookup_finds_fire_claim_and_its_policy_number():
    result = _claim_lookup(damage_type="fire damage")
    assert result["ok"] is True
    assert result["claims"][0]["claim_id"] == "CLM-1010"
    assert result["claims"][0]["policy_number"] == "POLICY-5010"


def test_policy_and_coverage_tools_read_json_records():
    assert _policy_lookup("POLICY-5010")["policy"]["policy_number"] == "POLICY-5010"
    result = _coverage_check("CLM-1010")
    assert result["coverage"]["coverage_result"] == "needs_review"


def test_missing_estimate_vehicle_type_is_reported_and_severity_defaults():
    missing_vehicle = _rate_card_estimate(damage_type="front_bumper")
    assert missing_vehicle["ok"] is False
    assert "Vehicle type is required" in missing_vehicle["message"]

    estimate = _rate_card_estimate(damage_type="front_bumper", vehicle_type="hatchback")
    assert estimate["ok"] is True
    assert estimate["estimate"]["total"] == 29500.0


def test_gemini_text_blocks_are_rendered_as_plain_text():
    assert _content_as_text([{"type": "text", "text": "A normal answer."}]) == "A normal answer."


def test_all_manifest_pdf_pages_have_required_metadata_after_chunking():
    pages = load_claims_pdfs()
    chunks = recursive_chunks(pages, chunk_size=700, chunk_overlap=100)
    assert {page.metadata["document_id"] for page in pages} == {
        f"POL-{number:03d}" for number in range(1, 7)
    } | {f"SOP-{number:03d}" for number in range(1, 6)} | {
        f"HIST-{number:03d}" for number in range(1, 9)
    }
    required = {
        "document_id",
        "source_type",
        "title",
        "version",
        "department",
        "access_level",
        "source_group",
        "source_id",
        "page_number",
        "section",
    }
    assert all(required.issubset(chunk.metadata) for chunk in chunks)
    assert all(chunk.metadata["source_id"] == chunk.metadata["document_id"] for chunk in chunks)
    historical = [chunk for chunk in chunks if chunk.metadata["source_type"] == "historical_claim"]
    assert historical and all("created_date" in chunk.metadata for chunk in historical)


def test_claim_tools_show_current_decision_and_accept_lowercase_ids():
    from knowledge_hub.data.review_records import create_review_request, record_review_decision

    review = create_review_request("test", "CLM-1001", "human_review", "Check damage", [])
    assert _claim_lookup("clm-1001")["claims"][0]["claim_status"] == "awaiting_review"
    record_review_decision(review["review_id"], "approve", "reviewer", "Approved after inspection.")
    for claim in [
        _claim_lookup("clm-1001")["claims"][0],
        _coverage_check(" clm-1001 ")["claim"],
        _rate_card_estimate(claim_id=" clm-1001 ")["claim"],
    ]:
        assert claim["claim_status"] == "approved_for_progression"


def test_estimate_does_not_guess_missing_severity_for_a_claim(monkeypatch):
    from knowledge_hub.chat import chat_tools
    monkeypatch.setattr(chat_tools, "get_claim", lambda _, owner: {
        "claim_id": "CLM-1001", "damage_type": "windscreen", "vehicle_type": "sedan"
    })
    result = _rate_card_estimate(claim_id="CLM-1001")
    assert not result["ok"] and "severity" in result["message"]
