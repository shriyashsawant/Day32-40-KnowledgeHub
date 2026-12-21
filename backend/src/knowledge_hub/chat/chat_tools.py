"""The tool descriptions and typed arguments tell Gemini what it can request."""

from langchain_core.tools import tool

from knowledge_hub.claims.coverage_rules import lookup_policy_coverage
from knowledge_hub.claims.repair_estimates import calculate_estimate
from knowledge_hub.data.claim_and_policy_records import get_all_claims, get_claim, get_policy, policy_document_ids, registered_policy_numbers
from knowledge_hub.data.review_records import latest_review_statuses, reviewed_claim_ids
from knowledge_hub.retrieve.offline_pdf_search import search_synthetic_pack
from knowledge_hub.retrieve.claim_document_search import search_claim_documents


def _normalize(value: str) -> str:
    """Match natural labels like 'fire damage' to JSON's 'fire_damage'."""
    return value.strip().casefold().replace("-", "_").replace(" ", "_")


def _refresh_status(claims):
    """Give chat the same current status as the dashboard."""
    statuses = latest_review_statuses([claim["claim_id"] for claim in claims])
    for claim in claims:
        if claim["claim_id"] in statuses:
            claim["claim_status"] = statuses[claim["claim_id"]]


def _claim_lookup(
    claim_id: str | None = None,
    damage_type: str | None = None,
    customer_id: str | None = None,
    list_all: bool = False,
) -> dict:
    """Look up claims, scoped to the selected demo customer when applicable."""
    if not claim_id and not damage_type and not list_all:
        return {"ok": False, "claims": [], "message": "Provide a claim ID or damage type."}
    if claim_id:
        # An exact ID needs only one record. Keep the customer filter in the SQL query.
        claim_id = claim_id.strip().upper()
        claim = get_claim(claim_id, customer_id)
        matches = [claim] if claim else []
    else:
        matches = get_all_claims(customer_id)

    if damage_type:
        damage = _normalize(damage_type)
        matches = [claim for claim in matches if claim["damage_type"].casefold() == damage]
    message = None
    if list_all and customer_id and not matches:
        message = "No registered claims are linked to the selected demo customer."
    _refresh_status(matches)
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


def _visible_claim(claim_id: str, customer_id: str | None):
    claim_id = claim_id.strip().upper()
    claim = get_claim(claim_id, customer_id)
    if claim:
        _refresh_status([claim])
    return claim


def _coverage_check(claim_id: str, customer_id: str | None = None) -> dict:
    """Run deterministic coverage rules for one identified claim."""
    claim = _visible_claim(claim_id, customer_id)
    if claim is None:
        return {"ok": False, "message": f"No claim found for {claim_id}."}
    coverage = lookup_policy_coverage(
        claim["policy_number"], claim["incident_date"], claim["damage_type"]
    )
    return {"ok": coverage["ok"], "claim": claim, "coverage": coverage}


def _rate_card_estimate(
    damage_type: str | None = None,
    vehicle_type: str | None = None,
    customer_id: str | None = None,
    claim_id: str | None = None,
    severity: str = "moderate",
) -> dict:
    """Only standalone estimates may use a default severity."""
    claim = _visible_claim(claim_id, customer_id) if claim_id else None
    if claim_id and claim is None:
        return {"ok": False, "message": f"No claim found for {claim_id}."}
    if claim:
        damage_type = claim.get("damage_type")
        vehicle_type = claim.get("vehicle_type")
        severity = claim.get("severity")
        if not severity:
            return {"ok": False, "message": "The claim needs a severity before estimating repairs."}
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

    review_ids = set(reviewed_claim_ids()) if role == "claims_reviewer" else None

    def outside_review_scope(claim_id):
        return review_ids is not None and claim_id.strip().upper() not in review_ids

    @tool
    def search_policy_documents(query: str, compare_policies: bool = False) -> dict:
        """Find wording or procedures. Set compare_policies for which policy covers a loss."""
        try:
            if compare_policies:
                pages = search_claim_documents(
                    query, role, source_types=["policy"], document_ids=policy_document_ids()
                )
                return {"ok": True, "results": pages}
            return {"ok": True, "results": search_claim_documents(query, role, top_k=5)}
        except RuntimeError as error:
            return {"ok": False, "message": str(error), "results": []}

    @tool
    def lookup_claims(
        claim_id: str | None = None, damage_type: str | None = None, list_all: bool = False
    ) -> dict:
        """Find claims by ID or damage type. Set list_all for all visible claims."""
        if claim_id and outside_review_scope(claim_id):
            return {"ok": False, "claims": []}
        result = _claim_lookup(claim_id, damage_type, owner, list_all)
        if review_ids is not None:
            result["claims"] = [c for c in result["claims"] if c["claim_id"] in review_ids]
            result["ok"] = bool(result["claims"])
        return result

    @tool
    def lookup_policy(policy_number: str) -> dict:
        """Read one policy record by policy number."""
        return _policy_lookup(policy_number, owner)

    @tool
    def check_claim_coverage(claim_id: str) -> dict:
        """Check the policy period and coverage rules for one registered claim ID."""
        if outside_review_scope(claim_id):
            return {"ok": False, "message": "No matching claim in review history."}
        result = _coverage_check(claim_id, owner)
        if result["ok"]:
            # The record already identifies the PDF, so no embedding call is needed.
            document_id = result["coverage"]["applicable_clauses"][0]
            result["results"] = search_synthetic_pack(
                document_id, ["policy"], role=role, document_id=document_id
            )
        return result

    @tool
    def estimate_repair_cost(
        damage_type: str | None = None, vehicle_type: str | None = None,
        claim_id: str | None = None, severity: str = "moderate",
    ) -> dict:
        """Estimate repairs and allowances by claim ID or damage, vehicle and severity."""
        if claim_id and outside_review_scope(claim_id):
            return {"ok": False, "message": "No matching claim in review history."}
        return _rate_card_estimate(damage_type, vehicle_type, owner, claim_id, severity)

    return [
        search_policy_documents,
        lookup_claims,
        lookup_policy,
        check_claim_coverage,
        estimate_repair_cost,
    ]
