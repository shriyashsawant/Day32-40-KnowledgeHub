"""Validate customer input and evidence before opening a database transaction."""

from datetime import date
from math import isfinite

from knowledge_hub.data.claim_and_policy_records import get_policy, load_json

EVIDENCE_OPTIONS = {
    "policy_schedule": "Policy schedule",
    "damage_photos": "Damage photos",
    "police_report": "Police/incident report",
    "fire_authority_report": "Fire authority report",
    "inspection_findings": "Inspection findings",
    "keys_information": "Keys information",
}


def validate_submission(
    policy_number: str,
    incident_date: str,
    vehicle_type: str,
    damage_type: str,
    severity: str,
    description: str,
    claimed_amount: float,
) -> str:
    """Check policy, vehicle and incident details and return the normalized date."""
    rate_card = load_json("structured_data/rate_card.json")
    if get_policy(policy_number) is None:
        raise ValueError("Select a valid sample policy.")
    if vehicle_type not in rate_card["labour_rate_per_hour"]:
        raise ValueError("Select a valid vehicle type.")
    if damage_type not in rate_card["damage_types"]:
        raise ValueError("Select a valid damage type.")
    if severity not in rate_card["severity_multiplier"]:
        raise ValueError("Select a valid severity.")
    try:
        incident = date.fromisoformat(incident_date)
    except ValueError as error:
        raise ValueError("Incident date must be a valid date.") from error
    if incident > date.today():
        raise ValueError("Incident date cannot be in the future.")
    words = description.strip().split()
    if not 20 <= len(description.strip()) <= 1000 or len(words) < 3:
        raise ValueError("Describe what happened in at least 20 characters and three words.")
    if not isfinite(claimed_amount):
        raise ValueError("Enter a finite claim amount.")
    if claimed_amount < 0:
        raise ValueError("Claimed amount cannot be negative.")
    return incident.isoformat()


def check_evidence(damage_type: str, evidence_present: list[str]) -> tuple[list[str], list[str]]:
    """Return supplied and missing evidence for this type of damage."""
    if not set(evidence_present).issubset(EVIDENCE_OPTIONS):
        raise ValueError("The evidence checklist contains an unsupported item.")

    present = ["incident_description", *sorted(set(evidence_present))]
    required = {"policy_schedule", "damage_photos"}
    if damage_type == "theft":
        required.update({"police_report", "keys_information"})
    if damage_type == "fire_damage":
        required.update({"fire_authority_report", "inspection_findings"})
    missing = sorted(required - set(evidence_present))
    return present, missing


def require_complete_evidence(missing: list[str]) -> None:
    """Block registration until the customer supplies all required items."""
    if missing:
        labels = ", ".join(EVIDENCE_OPTIONS[item] for item in missing)
        raise ValueError(f"Cannot register yet: required evidence is missing ({labels}).")
