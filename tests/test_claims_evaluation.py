import pytest

from backend.scripts.evaluate_claims import evaluate, ranking_metrics
from knowledge_hub.claims import search_synthetic_pack


@pytest.mark.parametrize("role,scored", [("claims_reviewer", 18), ("claims_officer", 17), ("customer", 17)])
def test_claims_benchmark_roles_and_unanswerable_questions(role, scored):
    report = evaluate(role)
    assert report["questions"] == 20
    assert report["scored"] == scored
    assert report["unanswerable"] == 2
    assert report["hit"] + report["miss"] == scored
    assert report["metrics"]["hit_rate_at_5"] == report["source_hit_rate"]
    assert 0 <= report["metrics"]["precision_at_5"] <= 1
    assert 0 <= report["metrics"]["recall_at_5"] <= 1
    assert 0 <= report["metrics"]["mrr"] <= 1
    assert 0 <= report["metrics"]["map_at_5"] <= 1
    assert 0 <= report["metrics"]["ndcg_at_5"] <= 1
    historical = next(row for row in report["results"] if row["id"] == "Q18")
    if role == "claims_reviewer":
        assert historical["retrieved_sources"][0] == "HIST-006"
    else:
        assert historical["status"] == "restricted"
        assert not any(doc.startswith("HIST-") for row in report["results"] for doc in row["retrieved_sources"])


def test_ranking_metrics_ignore_duplicate_source_ids():
    metrics = ranking_metrics(
        ["POL-A", "POL-B"],
        ["POL-X", "POL-A", "POL-A"],
        k=5,
    )
    assert metrics["precision_at_5"] == pytest.approx(0.2)
    assert metrics["recall_at_5"] == pytest.approx(0.5)
    assert metrics["f1_at_5"] == pytest.approx(2 / 7)
    assert metrics["reciprocal_rank"] == pytest.approx(0.5)
    assert metrics["average_precision_at_5"] == pytest.approx(0.25)


def test_explicit_document_id_wins_without_bypassing_role():
    assert search_synthetic_pack("HIST-008", role="claims_reviewer")[0]["document_id"] == "HIST-008"
    assert search_synthetic_pack("HIST-008", role="customer") == []


def test_hybrid_generation_uses_claims_evidence_without_a_live_model(monkeypatch):
    from langchain_core.runnables import RunnableLambda
    from knowledge_hub.retrieve import standalone_document_qa as rag
    from backend.scripts import evaluate_claims

    calls = []

    def search(question, role, top_k):
        calls.append((role, top_k))
        return [{"document_id": "SOP-001", "section": 1, "text": "Sample passage"}]

    def fake_answer(prompt):
        assert "Sample passage" in prompt.to_string()
        return "Sample answer [SOP-001, page 1]"

    chain = rag.build_rag_chain(model=RunnableLambda(fake_answer))
    monkeypatch.setattr(rag, "build_rag_chain", lambda: chain)
    monkeypatch.setattr(evaluate_claims, "search_claim_documents", search)
    report = evaluate("claims_officer", "hybrid", generate=True)
    assert calls == [("claims_officer", 5)] * 20
    assert report["results"][0]["answer"].startswith("Sample answer")
    assert report["results"][-1]["review"] == "check abstention"


def test_indexed_search_filters_before_search_and_deduplicates_pages(monkeypatch):
    from unittest.mock import Mock

    from langchain_core.documents import Document
    from knowledge_hub.retrieve import claim_document_search as search

    store = Mock()
    store.get.return_value = {
        "ids": ["1"], "documents": ["Cover"], "metadatas": [{"source_type": "policy"}]
    }
    page = Document(id="1", page_content="Cover", metadata={"document_id": "POL-001", "source_type": "policy", "page_number": 2})
    hidden = Document(id="2", page_content="Private", metadata={"source_type": "historical_claim"})
    store.similarity_search.return_value = [page, page, hidden]
    monkeypatch.setattr(search.vector_store, "open_vector_store", lambda collection_name: store)

    results = search.search_claim_documents("glass", "customer", top_k=3)
    store.get.assert_called_once_with(
        where={"source_type": {"$in": ["policy", "sop"]}}, include=["documents", "metadatas"]
    )
    store.similarity_search.assert_called_once_with(
        "glass", k=3, filter={"source_type": {"$in": ["policy", "sop"]}}
    )
    assert results == [{"text": "Cover", "document_id": "POL-001", "source_type": "policy", "section": 2}]


def test_rrf_promotes_shared_match_and_keeps_equal_text_from_distinct_sources():
    from unittest.mock import Mock
    from langchain_core.documents import Document
    from knowledge_hub.retrieve.vector_and_keyword_search import hybrid_search

    store = Mock()
    store.get.return_value = {
        "ids": ["a", "b", "c", "d", "e"],
        "documents": ["other", "glass", "other", "motor", "claim"],
        "metadatas": [{} for _ in range(5)],
    }
    store.similarity_search.return_value = [
        Document(id="a", page_content="other"),
        Document(id="b", page_content="glass"),
        Document(id="c", page_content="other"),
    ]
    matches = hybrid_search(store, "glass", 3, {"source_type": "policy"})
    assert [doc.metadata["chunk_id"] for doc in matches] == ["b", "a", "c"]
