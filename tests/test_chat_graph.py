"""Tests for deterministic LangGraph routing and tool execution."""

from langchain_core.messages import AIMessage, HumanMessage

from knowledge_hub.chat_graph import CHAT_GRAPH, _content_as_text, _estimate_tool, answer_chat, route_question
from knowledge_hub.chunking import recursive_chunks
from scripts.ingest_claims_pack import load_claims_pdfs


def test_route_sends_damage_cost_question_to_estimate_tool():
    state = route_question({"messages": [HumanMessage(content="my frotnbumper is damaged how much will it cost")]})
    assert state["route"] == "repair_estimate"


def test_json_rate_card_estimate_handles_adjacent_typo_and_missing_contractor():
    result = _estimate_tool("my frotnbumper is damaged how much will it cost and who is the contractor")
    assert result["ok"] is True
    assert result["estimates"][0]["estimate"]["total"] == 29500.0
    assert "No assigned repair contractor" in result["contractor"]


def test_greeting_does_not_require_gemini():
    result = answer_chat("hi")
    assert result["route"] == "greeting"
    assert "Hello" in result["answer"]


def test_gemini_text_blocks_are_returned_as_plain_text():
    assert _content_as_text([{"type": "text", "text": "Grounded answer."}]) == "Grounded answer."


def test_langgraph_executes_bound_tool_then_generates_answer(monkeypatch):
    class FakeModel:
        def bind_tools(self, tools):
            self.tools = tools
            return self

        def invoke(self, messages):
            if not any(getattr(message, "tool_calls", []) for message in messages):
                return AIMessage(content="", tool_calls=[{
                    "name": "repair_estimate",
                    "args": {"question": "front bumper"},
                    "id": "call-estimate",
                    "type": "tool_call",
                }])
            return AIMessage(content="Indicative estimate: INR 29,500. No contractor is recorded.")

    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI", lambda **kwargs: FakeModel())
    result = CHAT_GRAPH.invoke(
        {"messages": [HumanMessage(content="How much for front bumper?")], "role": "claims_officer"},
        config={"recursion_limit": 12},
    )
    assert result["route"] == "repair_estimate"
    assert "No contractor is recorded" in result["messages"][-1].content


def test_all_manifest_pdf_pages_have_required_metadata_after_chunking():
    pages = load_claims_pdfs()
    chunks = recursive_chunks(pages, chunk_size=700, chunk_overlap=100)
    assert {page.metadata["document_id"] for page in pages} == {
        f"POL-{number:03d}" for number in range(1, 7)
    } | {f"SOP-{number:03d}" for number in range(1, 6)} | {
        f"HIST-{number:03d}" for number in range(1, 9)
    }
    required = {"document_id", "source_type", "title", "version", "department", "access_level", "source_group", "source_id", "page_number", "section"}
    assert all(required.issubset(chunk.metadata) for chunk in chunks)
    assert all(chunk.metadata["source_id"] == chunk.metadata["document_id"] for chunk in chunks)
    historical = [chunk for chunk in chunks if chunk.metadata["source_type"] == "historical_claim"]
    assert historical and all("created_date" in chunk.metadata for chunk in historical)
