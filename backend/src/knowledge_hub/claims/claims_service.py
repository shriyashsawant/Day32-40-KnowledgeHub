"""Deterministic access to the fictional claims-pack JSON data."""

from datetime import date
from typing import Any

from knowledge_hub.data.claims_data import get_claim, get_policy, load_json


def get_claim_details(claim_id: str) -> dict[str, Any]:
    """Return one synthetic claim without model-generated changes."""
    if not claim_id.strip():
        return {"ok": False, "error_code": "INVALID_ARGUMENT", "message": "claim_id is required"}
    claim = get_claim(claim_id.strip())
    if claim is None:
        return {
            "ok": False,
            "error_code": "CLAIM_NOT_FOUND",
            "message": f"No claim found for {claim_id}",
        }
    return {"ok": True, "claim": claim}


def lookup_policy_coverage(policy_number: str, incident_date: str, damage_type: str) -> dict[str, Any]:
    """Apply deterministic policy-period and coverage rules from JSON fixtures."""
    if not policy_number.strip() or not damage_type.strip():
        return {
            "ok": False,
            "error_code": "INVALID_ARGUMENT",
            "message": "policy_number and damage_type are required",
        }
    try:
        incident = date.fromisoformat(incident_date)
    except (TypeError, ValueError):
        return {
            "ok": False,
            "error_code": "INVALID_ARGUMENT",
            "message": "incident_date must use YYYY-MM-DD",
        }
    policy = get_policy(policy_number)
    if policy is None:
        return {
            "ok": False,
            "error_code": "POLICY_NOT_FOUND",
            "message": f"No policy found for {policy_number}",
        }

    rules = {item["rule_id"]: item for item in load_json("structured_data/coverage_rules.json")["rules"]}
    rule_id, result = "UNMATCHED-001", "needs_review"
    if incident < date.fromisoformat(policy["effective_date"]) or incident > date.fromisoformat(
        policy["expiry_date"]
    ):
        rule_id, result = "PERIOD-001", "not_covered"
    elif policy.get("cancelled_effective_date") and incident >= date.fromisoformat(
        policy["cancelled_effective_date"]
    ):
        rule_id, result = "CANCEL-001", "not_covered"
    elif policy["policy_type"] == "third_party_only":
        rule_id, result = "TP-OWN-001", "not_covered"
    elif damage_type.casefold() in {"wear_and_tear", "mechanical_breakdown"}:
        rule_id, result = "WEAR-001", "not_covered"
    elif policy["policy_type"] == "comprehensive":
        rule_id, result = "OD-ACC-001", "needs_review"
    rule = rules.get(rule_id, {"reason": "No sample rule matched; human review is required."})
    return {
        "ok": True,
        "policy_active_on_incident_date": result != "not_covered"
        or rule_id not in {"PERIOD-001", "CANCEL-001"},
        "coverage_result": result,
        "applicable_clauses": [policy["document_id"]],
        "exclusions_checked": ["WEAR-001"],
        "rule_ids": [rule_id],
        "reason": rule["reason"],
        "policy_period": {
            "effective_date": policy["effective_date"],
            "expiry_date": policy["expiry_date"],
        },
    }
