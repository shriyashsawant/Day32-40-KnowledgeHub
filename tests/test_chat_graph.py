"""Tests for LLM-led tool selection and deterministic tool execution."""

from langchain_core.messages import AIMessage

from knowledge_hub.chat_graph import (
    CHAT_GRAPH,
    RequestPlan,
    _claim_lookup,
    _content_as_text,
    _coverage_check,
    _policy_lookup,
    _rate_card_estimate,
    answer_chat,
)
from knowledge_hub.chunking import recursive_chunks
from scripts.ingest_claims_pack import load_claims_pdfs


def test_graph_has_one_planner_five_specialists_and_one_writer():
    nodes = set(CHAT_GRAPH.get_graph().nodes)
    assert {
        "extract_request", "claim_agent", "rate_card_agent",
        "policy_agent", "coverage_agent", "document_agent", "write_answer",
    }.issubset(nodes)


def test_claim_lookup_finds_fire_claim_and_its_policy_number():
    result = _claim_lookup(damage_type="fire damage")
    assert result["ok"] is True
    assert result["claims"][0]["claim_id"] == "CLM-1010"
    assert result["claims"][0]["policy_number"] == "POLICY-5010"


def test_gemini_text_blocks_are_rendered_as_plain_text():
    assert _content_as_text([{"type": "text", "text": "A normal answer."}]) == "A normal answer."


def test_policy_and_coverage_tools_read_json_records():
    assert _policy_lookup("POLICY-5010")["policy"]["policy_number"] == "POLICY-5010"
    result = _coverage_check("CLM-1010")
    assert result["coverage"]["coverage_result"] == "needs_review"


def test_chat_answers_policy_number_with_claim_lookup(monkeypatch):
    class FakeModel:
        def with_structured_output(self, schema):
            self.extracting = True
            return self

        def invoke(self, messages):
            if getattr(self, "extracting", False):
                return RequestPlan(actions=["claim_lookup"], damage_type="fire damage")
            return AIMessage(content="The fire-damage claim is CLM-1010 and its policy number is POLICY-5010.")

    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI", lambda **kwargs: FakeModel())
    result = answer_chat("what is the policy number for fire damage")
    assert result["route"] == "deterministic_workflow"
    assert "POLICY-5010" in result["answer"]
    assert {"source": "claims.json", "page": "CLM-1010"} in result["sources"]
    assert "[claims.json, CLM-1010]" in result["answer"]


def test_specialist_graph_runs_a_fixed_sequence_without_react_loop(monkeypatch):
    extraction_calls = []
    answer_calls = []

    class FakeModel:
        def with_structured_output(self, schema):
            self.extracting = True
            return self

        def invoke(self, messages):
            if getattr(self, "extracting", False):
                extraction_calls.append(1)
                return RequestPlan(actions=["claim_lookup"], damage_type="fire damage")
            answer_calls.append(1)
            return AIMessage(content="CLM-1010 uses POLICY-5010.")

    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI", lambda **kwargs: FakeModel())
    result = answer_chat("what is the policy number for fire damage")
    assert extraction_calls == [1]
    assert answer_calls == [1]
    assert "POLICY-5010" in result["answer"]


def test_json_rate_card_estimate_loads_claim_inputs_from_claim_id():
    result = _rate_card_estimate(claim_id="CLM-1004")
    assert result["ok"] is True
    assert result["estimate"]["total"] == 29500.0
    assert result["claim"]["claim_id"] == "CLM-1004"


def test_greeting_plan_has_no_tools_and_writer_answers(monkeypatch):
    class FakeModel:
        def with_structured_output(self, schema):
            self.extracting = True
            return self

        def invoke(self, messages):
            if getattr(self, "extracting", False):
                return RequestPlan()
            return AIMessage(content="Hello! How can I help with a synthetic claim?")

    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI", lambda **kwargs: FakeModel())
    result = answer_chat("hi")
    assert result["route"] == "deterministic_workflow"
    assert "Hello" in result["answer"]


def test_rate_card_specialist_runs_selected_claim_estimate(monkeypatch):
    class FakeModel:
        def with_structured_output(self, schema):
            self.extracting = True
            return self

        def invoke(self, messages):
            if getattr(self, "extracting", False):
                return RequestPlan(actions=["rate_card_estimate"], claim_id="CLM-1004")
            return AIMessage(content="Indicative estimate: INR 29,500.")

    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI", lambda **kwargs: FakeModel())
    result = answer_chat("How much for front bumper?")
    assert "29,500" in result["answer"]
    assert {"source": "claims.json", "page": "CLM-1004"} in result["sources"]
    assert {"source": "rate_card.json", "page": "RC-2026-01"} in result["sources"]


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
