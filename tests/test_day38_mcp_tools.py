"""Check the simple MCP service wrappers without starting an MCP process."""

# Import pytest for the small deterministic test cases.
import pytest
# Import the Day 38 functions directly to test their stable result envelopes.
from knowledge_hub import day38_mcp_tools as tools


# Verify the included sample claim is returned without rewriting its fields.
def test_claim_lookup_returns_synthetic_record():
    # Read the known fictional sample claim.
    result = tools.get_claim_details("CLM-1004")
    # Check the success envelope and stable identifier.
    assert result["ok"] is True
    assert result["claim"]["claim_id"] == "CLM-1004"


# Verify unknown IDs produce a stable not-found code.
def test_unknown_claim_has_stable_error():
    # Look up an ID absent from the sample pack.
    result = tools.get_claim_details("CLM-9999")
    # Assert no claim facts are fabricated.
    assert result["error_code"] == "CLAIM_NOT_FOUND"


# Verify policy coverage stays deterministic and review-oriented.
def test_coverage_for_active_comprehensive_policy_needs_review():
    # Apply sample rules to the known active synthetic policy.
    result = tools.lookup_policy_coverage("POLICY-5004", "2026-10-18", "front_bumper")
    # Check date and coverage fields required by the MCP contract.
    assert result["policy_active_on_incident_date"] is True
    assert result["coverage_result"] == "needs_review"
    assert result["rule_ids"] == ["OD-ACC-001"]


# Verify bad dates and unknown access roles fail with stable codes.
def test_invalid_date_and_unknown_role_are_rejected():
    # Submit a malformed ISO date.
    bad_date = tools.lookup_policy_coverage("POLICY-5004", "yesterday", "front_bumper")
    # Submit a search with no authorized role.
    denied = tools.search_knowledge("policy wording", role="unknown")
    # Check both controlled outcomes.
    assert bad_date["error_code"] == "INVALID_ARGUMENT"
    assert denied["error_code"] == "PERMISSION_DENIED"


# Verify search validates source filters and caps result counts.
@pytest.mark.parametrize("source_types, top_k", [(["secret"], 3), (["sop"], 6)])
def test_search_rejects_unsafe_filters_and_unbounded_count(source_types, top_k):
    # Return a controlled validation response before touching Chroma.
    result = tools.search_knowledge("survey", source_types, top_k)
    # Confirm invalid requests do not start a retrieval call.
    assert result["error_code"] == "INVALID_ARGUMENT"


# Verify the cleaned synthetic pack supplies cited evidence before a pack index exists.
def test_search_falls_back_to_synthetic_pdf_citations(monkeypatch):
    # Simulate a Chroma collection that has not indexed the motor claims pack.
    monkeypatch.setattr("knowledge_hub.retrieval.hybrid_search", lambda *args, **kwargs: [])
    # Search the local SOP corpus with the approved officer role.
    result = tools.search_knowledge("documents required before surveyor inspection", ["sop"], 5)
    # Confirm search returns actual pack sources with page-level citation fields.
    assert result["ok"] is True
    assert result["results"]
    assert result["results"][0]["document_id"].startswith("SOP-")
    assert result["results"][0]["section"] >= 1


# Verify a reviewer can access historical context while officers cannot.
def test_historical_claims_are_hidden_from_officers(monkeypatch):
    # Keep Chroma empty so this checks the role gate on pack fallback only.
    monkeypatch.setattr("knowledge_hub.retrieval.hybrid_search", lambda *args, **kwargs: [])
    # Search historical examples as the default officer role.
    officer = tools.search_knowledge("claim accident repair amount", ["historical_claim"], 5)
    # Repeat with a trusted reviewer role supplied by application configuration.
    reviewer = tools.search_knowledge("claim accident repair amount", ["historical_claim"], 5, role="claims_reviewer")
    # Check officer receives no restricted text while reviewer gets citations.
    assert officer["results"] == []
    assert reviewer["results"]
    assert all(item["source_type"] == "historical_claim" for item in reviewer["results"])
