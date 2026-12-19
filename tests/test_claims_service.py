"""Tests for deterministic JSON-backed claims services."""

import pytest

from knowledge_hub.claims import claims_service
from knowledge_hub.retrieve import offline_pdf_search as offline, claims_rag as search


def test_claim_lookup_returns_fictional_record():
    result = claims_service.get_claim_details("CLM-1004")
    assert result["ok"] is True
    assert result["claim"]["claim_id"] == "CLM-1004"


def test_unknown_claim_and_invalid_date_are_controlled():
    assert claims_service.get_claim_details("CLM-9999")["error_code"] == "CLAIM_NOT_FOUND"
    result = claims_service.lookup_policy_coverage("POLICY-5004", "yesterday", "front_bumper")
    assert result["error_code"] == "INVALID_ARGUMENT"


def test_active_comprehensive_policy_routes_to_review():
    result = claims_service.lookup_policy_coverage("POLICY-5004", "2026-10-18", "front_bumper")
    assert result["coverage_result"] == "needs_review"
    assert result["rule_ids"] == ["OD-ACC-001"]


def test_document_search_role_gate_and_empty_index(monkeypatch):
    with pytest.raises(PermissionError):
        search.search_claim_documents("policy wording", role="unknown")
    with pytest.raises(PermissionError):
        search.search_claim_documents("policy wording", role="auditor")
    class EmptyStore:
        def get(self, include, where=None):
            return {"ids": []}
    monkeypatch.setattr("knowledge_hub.ingest.vector_store.open_vector_store", lambda **kwargs: EmptyStore())
    with pytest.raises(RuntimeError, match="index is empty"):
        search.search_claim_documents("policy wording", role="claims_officer")


def test_offline_fixture_search_hides_historical_claims_from_officers():
    officer = offline.search_synthetic_pack("claim accident repair amount", ["historical_claim"], 5)
    reviewer = offline.search_synthetic_pack(
        "claim accident repair amount", ["historical_claim"], 5, role="claims_reviewer"
    )
    assert officer == []
    assert reviewer
    assert all(item["source_type"] == "historical_claim" for item in reviewer)
