"""Tests for deterministic JSON-backed claims services."""

import pytest

from knowledge_hub.claims import coverage_rules as claims_service
from knowledge_hub.retrieve import offline_pdf_search as offline, claim_document_search as search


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


def test_engine_diagnostic_allowance_and_source():
    from knowledge_hub.chat.chat_tools import _rate_card_estimate

    estimate = _rate_card_estimate(claim_id="CLM-1009")["estimate"]
    standalone = _rate_card_estimate("engine failure", "sedan", severity="major")
    assert standalone["estimate"] == estimate
    assert estimate["rate_card_id"] == "RC-2026-01"
    assert estimate["line_items"] == [
        {"item": "diagnostic_allowance", "base_amount": 3500, "amount": 4725}
    ]
    assert estimate["labour"] == 10800
    assert estimate["subtotal"] == 15525
    assert estimate["tax"] == 2794.50
    assert estimate["total"] == 18319.50


def test_each_rate_card_total_matches_displayed_charges():
    from knowledge_hub.claims.repair_estimates import calculate_estimate
    from knowledge_hub.data.claim_and_policy_records import load_json

    card = load_json("structured_data/rate_card.json")
    for damage in card["damage_types"]:
        for vehicle in card["labour_rate_per_hour"]:
            for severity in card["severity_multiplier"]:
                result = calculate_estimate(damage, vehicle, severity)
                items = sum(item["amount"] for item in result["line_items"])
                assert result["subtotal"] == round(items + result["labour"], 2)
                assert result["tax"] == round(result["subtotal"] * card["tax_rate"], 2)
                assert result["total"] == round(result["subtotal"] + result["tax"], 2)


@pytest.mark.parametrize("damage, rule", [
    ("theft", "THEFT-001"),
    ("fire_damage", "FIRE-001"),
    ("engine_failure", "UNMATCHED-001"),
])
def test_non_collision_damage_needs_its_own_review(damage, rule):
    result = claims_service.lookup_policy_coverage("POLICY-5001", "2026-06-01", damage)
    assert result["rule_ids"] == [rule]
    assert result["coverage_result"] == "needs_review"
