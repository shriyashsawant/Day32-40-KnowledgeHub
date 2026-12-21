"""Read-only specialists. Each uses shared claim data and returns its own result."""

from knowledge_hub.claims.coverage_rules import lookup_policy_coverage
from knowledge_hub.claims.repair_estimates import calculate_estimate
from knowledge_hub.data.claim_and_policy_records import get_policy
from knowledge_hub.retrieve.offline_pdf_search import search_synthetic_pack


def policy_agent(state: dict) -> dict:
    """Check the policy period and coverage rules."""
    claim = state["claim"]
    return lookup_policy_coverage(
        claim["policy_number"], claim["incident_date"], claim["damage_type"]
    )


def evidence_agent(state: dict) -> dict:
    """Reuse saved sources on recovery or search local policy and SOP pages."""
    citations = []
    if state.get("review_request"):
        for source in state["review_request"]["request"]["evidence"]:
            document_id, _, section = source.partition(":")
            citations.append({"document_id": document_id, "section": section})
    else:
        query = f"{state['claim']['damage_type']} accident evidence claim inspection"
        policy = get_policy(state["claim"]["policy_number"])
        if not policy:
            return {"ok": False, "message": "Policy record missing."}
        pages = search_synthetic_pack(query, ["policy"], document_id=policy["document_id"])
        if not pages:
            return {"ok": False, "message": "Policy wording missing."}
        pages.extend(search_synthetic_pack(query, ["sop"], 4))
        for page in pages:
            citations.append({"document_id": page["document_id"], "section": page["section"]})
    if not citations:
        return {"ok": False, "message": "No supporting policy or procedure pages found."}
    return {"ok": True, "citations": citations}


def estimate_agent(state: dict) -> dict:
    """Apply the local rate card. Never assume a severity."""
    claim = state["claim"]
    return calculate_estimate(claim["damage_type"], claim["vehicle_type"], claim["severity"])
