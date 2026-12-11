"""Tests for LLM-led tool selection and deterministic tool execution."""

from langchain_core.messages import AIMessage, HumanMessage

from knowledge_hub.chat_graph import (
    CHAT_GRAPH,
    _claim_lookup_tool,
    _content_as_text,
    _coverage_check_tool,
    _policy_lookup_tool,
    _rate_card_estimate_tool,
    answer_chat,
)
from knowledge_hub.chunking import recursive_chunks
from scripts.ingest_claims_pack import load_claims_pdfs


def test_claim_lookup_finds_fire_claim_and_its_policy_number():
    result = _claim_lookup_tool(damage_type="fire damage")
    assert result["ok"] is True
    assert result["claims"][0]["claim_id"] == "CLM-1010"
    assert result["claims"][0]["policy_number"] == "POLICY-5010"


def test_policy_and_coverage_tools_read_json_records():
    assert _policy_lookup_tool("POLICY-5010")["policy"]["policy_number"] == "POLICY-5010"
    result = _coverage_check_tool("CLM-1010")
    assert result["coverage"]["coverage_result"] == "needs_review"


def test_chat_answers_policy_number_with_claim_lookup(monkeypatch):
    class FakeModel:
        def bind_tools(self, tools):
            self.tool_names = {tool.name for tool in tools}
            return self

        def invoke(self, messages):
            if not any(getattr(message, "tool_calls", []) for message in messages):
                assert self.tool_names == {
                    "claim_lookup", "rate_card_estimate", "policy_lookup",
                    "coverage_check", "document_retrieval",
                }
                return AIMessage(content="", tool_calls=[{
                    "name": "claim_lookup",
                    "args": {"damage_type": "fire_damage"},
                    "id": "call-claim-lookup",
                    "type": "tool_call",
                }])
            return AIMessage(content="The fire-damage claim is CLM-1010 and its policy number is POLICY-5010.")

    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI", lambda **kwargs: FakeModel())
    result = answer_chat("what is the policy number for fire damage")
    assert result["route"] == "tool_agent"
    assert "POLICY-5010" in result["answer"]
    assert {"source": "claims.json", "page": "CLM-1010"} in result["sources"]


def test_repeated_tool_calls_stop_with_a_helpful_response(monkeypatch):
    calls = []

    class RepeatingModel:
        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            calls.append(1)
            return AIMessage(content="", tool_calls=[{
                "name": "claim_lookup",
                "args": {"damage_type": "fire damage"},
                "id": f"repeat-{len(calls)}",
                "type": "tool_call",
            }])

    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI", lambda **kwargs: RepeatingModel())
    result = answer_chat("what is the policy number for fire damage")
    assert len(calls) == 4
    assert "couldn't complete" in result["answer"]


def test_json_rate_card_estimate_loads_claim_inputs_from_claim_id():
    result = _rate_card_estimate_tool(claim_id="CLM-1004")
    assert result["ok"] is True
    assert result["estimate"]["total"] == 29500.0
    assert result["claim"]["claim_id"] == "CLM-1004"


def test_greeting_is_handled_by_the_model_without_a_tool_call(monkeypatch):
    class FakeModel:
        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            return AIMessage(content="Hello! How can I help with a synthetic claim?")

    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI", lambda **kwargs: FakeModel())
    result = answer_chat("hi")
    assert result["route"] == "tool_agent"
    assert "Hello" in result["answer"]


def test_gemini_text_blocks_are_returned_as_plain_text():
    assert _content_as_text([{"type": "text", "text": "Grounded answer."}]) == "Grounded answer."


def test_langgraph_executes_bound_tool_then_generates_answer(monkeypatch):
    class FakeModel:
        def bind_tools(self, tools):
            self.tool_names = {tool.name for tool in tools}
            self.tools = tools
            return self

        def invoke(self, messages):
            if not any(getattr(message, "tool_calls", []) for message in messages):
                return AIMessage(content="", tool_calls=[{
                    "name": "rate_card_estimate",
                    "args": {"claim_id": "CLM-1004"},
                    "id": "call-estimate",
                    "type": "tool_call",
                }])
            return AIMessage(content="Indicative estimate: INR 29,500. No contractor is recorded.")

    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI", lambda **kwargs: FakeModel())
    result = CHAT_GRAPH.invoke(
        {"messages": [HumanMessage(content="How much for front bumper?")], "role": "claims_officer"},
        config={"recursion_limit": 12},
    )
    assert "route" not in result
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
