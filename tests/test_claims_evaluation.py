import pytest

from backend.scripts.evaluate_claims import evaluate
from knowledge_hub.claims import search_synthetic_pack


@pytest.mark.parametrize("role,scored", [("claims_reviewer", 18), ("claims_officer", 17), ("customer", 17)])
def test_claims_benchmark_roles_and_unanswerable_questions(role, scored):
    report = evaluate(role)
    assert report["questions"] == 20
    assert report["scored"] == scored
    assert report["unanswerable"] == 2
    assert report["hit"] + report["miss"] == scored
    historical = next(row for row in report["results"] if row["id"] == "Q18")
    if role == "claims_reviewer":
        assert historical["retrieved_sources"][0] == "HIST-006"
    else:
        assert historical["status"] == "restricted"
        assert not any(doc.startswith("HIST-") for row in report["results"] for doc in row["retrieved_sources"])


def test_explicit_document_id_wins_without_bypassing_role():
    assert search_synthetic_pack("HIST-008", role="claims_reviewer")[0]["document_id"] == "HIST-008"
    assert search_synthetic_pack("HIST-008", role="customer") == []


def test_hybrid_generation_uses_claims_evidence_without_a_live_model(monkeypatch):
    from langchain_core.runnables import RunnableLambda
    from knowledge_hub.retrieve import rag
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
