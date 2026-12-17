"""The tool descriptions and typed arguments tell Gemini what it can request."""

from langchain_core.tools import tool

from knowledge_hub.claims.claims_service import lookup_policy_coverage
from knowledge_hub.claims.estimates import calculate_estimate
from knowledge_hub.data.claim_intake import (
    get_registered_claim,
    list_registered_claims,
    registered_policy_numbers,
)
from knowledge_hub.data.claims_data import get_all_claims, get_claim, get_policy
from knowledge_hub.retrieve.search import search_claim_documents


def _normalize(value: str) -> str:
    """Match natural labels like 'fire damage' to JSON's 'fire_damage'."""
    return value.strip().casefold().replace("-", "_").replace(" ", "_")


def _claim_lookup(
    claim_id: str | None = None,
    damage_type: str | None = None,
    customer_id: str | None = None,
    list_all: bool = False,
) -> dict:
    """Look up claims, scoped to the selected demo customer when applicable."""
    if not claim_id and not damage_type and not list_all:
        return {"ok": False, "claims": [], "message": "Provide a claim ID or damage type."}
    if customer_id:
        claims = list_registered_claims(customer_id)
    else:
        claims = get_all_claims()
    normalized_damage = _normalize(damage_type) if damage_type else None
    matches = [
        claim
        for claim in claims
        if (not claim_id or claim["claim_id"].casefold() == claim_id.strip().casefold())
        and (not normalized_damage or claim["damage_type"].casefold() == normalized_damage)
    ]
    message = None
    if list_all and customer_id and not matches:
        message = "No registered claims are linked to the selected demo customer."
    result = {"ok": bool(matches), "claims": matches}
    if message:
        result["message"] = message
    return result


def _policy_lookup(policy_number: str, customer_id: str | None = None) -> dict:
    """Look up a policy record, checking demo-customer ownership."""
    policy_number = policy_number.strip().upper()
    if customer_id and policy_number not in registered_policy_numbers(customer_id):
        return {"ok": False, "message": "No registered policy is linked to this demo user."}
    policy = get_policy(policy_number)
    return {"ok": policy is not None, "policy": policy}


def _coverage_check(claim_id: str, customer_id: str | None = None) -> dict:
    """Run deterministic coverage rules for one identified claim."""
    if customer_id:
        claim = get_registered_claim(claim_id.strip(), customer_id)
    else:
        claim = get_claim(claim_id.strip())
    if claim is None:
        return {"ok": False, "message": f"No claim found for {claim_id}."}
    coverage = lookup_policy_coverage(
        claim["policy_number"], claim["incident_date"], claim["damage_type"]
    )
    return {"ok": True, "claim": claim, "coverage": coverage}


def _rate_card_estimate(
    damage_type: str | None = None,
    vehicle_type: str | None = None,
    customer_id: str | None = None,
    claim_id: str | None = None,
) -> dict:
    """Calculate an indicative rate-card estimate; severity defaults to moderate."""
    claim = None
    if claim_id:
        claim = get_registered_claim(claim_id, customer_id) if customer_id else get_claim(claim_id)
    if claim_id and claim is None:
        return {"ok": False, "message": f"No claim found for {claim_id}."}
    damage_type = damage_type or (claim or {}).get("damage_type")
    vehicle_type = vehicle_type or (claim or {}).get("vehicle_type")
    severity = (claim or {}).get("severity") or "moderate"
    if not damage_type:
        return {"ok": False, "message": "Describe the damaged part to estimate repair cost."}
    if not vehicle_type:
        return {
            "ok": False,
            "message": "Vehicle type is required for the estimate. Choose hatchback, sedan, or SUV.",
        }

    estimate = calculate_estimate(_normalize(damage_type), vehicle_type, severity)
    return {"ok": estimate.get("ok", False), "claim": claim, "estimate": estimate}


def build_tools(role: str, customer_id: str | None):
    """Bind access scope here so the model cannot choose a different customer."""
    if role not in {"customer", "claims_officer", "claims_reviewer"}:
        raise PermissionError("Unknown role")
    owner = customer_id if role == "customer" else None
    if role == "customer" and not (owner or "").strip():
        raise ValueError("Select a customer before starting chat.")

    @tool
    def search_policy_documents(query: str) -> dict:
        """Find policy wording and claims procedures. No claim ID is required."""
        try:
            return {"ok": True, "results": search_claim_documents(query, role, top_k=5)}
        except RuntimeError as error:
            return {"ok": False, "message": str(error), "results": []}

    @tool
    def lookup_claims(
        claim_id: str | None = None, damage_type: str | None = None, list_all: bool = False
    ) -> dict:
        """Find claims by ID or damage type. Set list_all for all visible claims."""
        return _claim_lookup(claim_id, damage_type, owner, list_all)

    @tool
    def lookup_policy(policy_number: str) -> dict:
        """Read one policy record by policy number."""
        return _policy_lookup(policy_number, owner)

    @tool
    def check_claim_coverage(claim_id: str) -> dict:
        """Check the policy period and coverage rules for one registered claim ID."""
        return _coverage_check(claim_id, owner)

    @tool
    def estimate_repair_cost(
        damage_type: str | None = None, vehicle_type: str | None = None, claim_id: str | None = None
    ) -> dict:
        """Estimate repairs from a claim ID or the damaged part and vehicle type."""
        return _rate_card_estimate(damage_type, vehicle_type, owner, claim_id)

    return [
        search_policy_documents,
        lookup_claims,
        lookup_policy,
        check_claim_coverage,
        estimate_repair_cost,
    ]
