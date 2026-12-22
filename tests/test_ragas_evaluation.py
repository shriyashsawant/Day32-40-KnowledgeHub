"""Validate RAGAS inputs without making evaluator-model calls."""

import pytest

from backend.scripts.evaluate_ragas import check_citations, load_generation_samples, summarize
from backend.scripts.evaluate_citations import evaluate_report


def test_ragas_samples_keep_grounded_answerable_rows_and_separate_abstentions():
    report = {
        "generated": True,
        "role": "claims_reviewer",
        "results": [
            {
                "id": "Q1",
                "question": "What is covered?",
                "status": "hit",
                "expected_facts": ["active period", "accidental event"],
                "answer": "Accidental loss is covered during the active period.",
                "retrieved_contexts": ["Cover accidental loss during the period."],
                "retrieved_citations": [{"source": "POL-001", "page": 2}],
            },
            {
                "id": "Q2",
                "question": "What is the unavailable limit?",
                "status": "unanswerable",
                "expected_facts": [],
                "answer": "The documents do not specify a limit.",
                "retrieved_contexts": [],
            },
        ],
    }

    samples, skipped, not_run = load_generation_samples(report)

    assert samples == [{
        "user_input": "What is covered?",
        "retrieved_contexts": ["Cover accidental loss during the period."],
        "retrieved_citations": [{"source": "POL-001", "page": 2}],
        "response": "Accidental loss is covered during the active period.",
        "reference": "active period; accidental event",
        "id": "Q1",
    }]
    assert skipped == 1
    assert not_run == 0
    assert summarize([{"scores": {
        "faithfulness": 0.9, "factual_correctness": 0.8,
        "answer_relevancy": 1.0, "context_recall": 0.7,
    }, "citation_grounding": {"citation_count": 2, "supported_citations": 1}}]) == {
        "faithfulness": 0.9, "factual_correctness": 0.8,
        "answer_relevancy": 1.0, "context_recall": 0.7,
        "citation_support_precision": 0.5,
    }


def test_ragas_rejects_private_sources_for_customer_report():
    report = {
        "generated": True,
        "role": "customer",
        "results": [{"id": "Q18", "retrieved_sources": ["HIST-006"]}],
    }
    with pytest.raises(PermissionError, match="Restricted historical source"):
        load_generation_samples(report)


def test_ragas_requires_generated_answers_with_references():
    with pytest.raises(ValueError, match="--generate"):
        load_generation_samples({"generated": False, "role": "customer", "results": []})


def test_citation_grounding_checks_cited_source_and_page_against_retrieval():
    result = check_citations(
        "The policy applies [POL-001, page 2]. The SOP says so [SOP-004, 4].",
        [{"source": "POL-001", "page": 2}],
    )
    assert result == {
        "citation_count": 2,
        "supported_citations": 1,
        "citation_support_precision": 0.5,
        "cited_pages": [
            {"source": "POL-001", "page": "2", "supported": True},
            {"source": "SOP-004", "page": "4", "supported": False},
        ],
    }


def test_citation_report_is_deterministic_and_does_not_need_ragas():
    report = evaluate_report({
        "generated": True,
        "role": "claims_officer",
        "results": [{
            "id": "Q1",
            "question": "What does the policy say?",
            "answer": "The policy says this [POL-001, page 2].",
            "retrieved_sources": ["POL-001"],
            "retrieved_citations": [{"source": "POL-001", "page": 2}],
        }],
    })
    assert report["citation_count"] == 1
    assert report["supported_citations"] == 1
    assert report["citation_support_precision"] == 1.0
