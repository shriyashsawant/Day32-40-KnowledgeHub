"""Customer submissions and officer registration in the shared SQLite database."""

from datetime import date
from typing import Any

from sqlalchemy import select, text

from knowledge_hub.data.claims_data import get_policy, load_json
from knowledge_hub.data.database import SessionLocal
from knowledge_hub.data.models import Submission

EVIDENCE_OPTIONS = {
    "policy_schedule": "Policy schedule",
    "damage_photos": "Damage photos",
    "police_report": "Police/incident report",
    "fire_authority_report": "Fire authority report",
    "inspection_findings": "Inspection findings",
    "keys_information": "Keys information",
}


def _as_dict(row: Submission) -> dict:
    """Return the saved fields without SQLAlchemy's internal state."""
    return {column.name: getattr(row, column.name) for column in Submission.__table__.columns}


def submit_claim(
    policy_number: str,
    incident_date: str,
    vehicle_type: str,
    damage_type: str,
    severity: str,
    description: str,
    claimed_amount: float,
    evidence_present: list[str],
    submission_id: int | None = None,
    customer_id: str = "customer-1001",
) -> dict[str, Any]:
    """Validate a new request or resubmission after an officer requested details."""
    policy_numbers = {item["policy_number"] for item in load_json("structured_data/policies.json")}
    rate_card = load_json("structured_data/rate_card.json")
    if policy_number not in policy_numbers or get_policy(policy_number) is None:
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
    if claimed_amount < 0:
        raise ValueError("Claimed amount cannot be negative.")
    if not set(evidence_present).issubset(EVIDENCE_OPTIONS):
        raise ValueError("The evidence checklist contains an unsupported item.")

    present = ["incident_description", *sorted(set(evidence_present))]
    required = {"policy_schedule", "damage_photos"}
    if damage_type == "theft":
        required.update({"police_report", "keys_information"})
    if damage_type == "fire_damage":
        required.update({"fire_authority_report", "inspection_findings"})
    missing = sorted(required - set(evidence_present))

    with SessionLocal.begin() as db:
        if submission_id is None:
            row = Submission(customer_id=customer_id)
            db.add(row)
        else:
            db.execute(text("BEGIN IMMEDIATE"))
            row = db.get(Submission, submission_id)
            if not row or row.customer_id != customer_id or row.status != "needs_information":
                raise ValueError("That request is not waiting for customer information.")

        row.policy_number = policy_number
        row.incident_date = incident.isoformat()
        row.vehicle_type = vehicle_type
        row.damage_type = damage_type
        row.severity = severity
        row.description = description.strip()
        row.claimed_amount = float(claimed_amount)
        row.evidence_present = present
        row.evidence_missing = missing
        row.status = "submitted"
        row.officer_note = None
        db.flush()
        return _as_dict(row)


def list_submissions(status=None, customer_id=None) -> list[dict]:
    """Filter the officer queue or show one customer's returned requests."""
    query = select(Submission).order_by(Submission.id.desc())
    if status:
        query = query.filter_by(status=status)
    if customer_id:
        query = query.filter_by(customer_id=customer_id)
    with SessionLocal() as db:
        return [_as_dict(row) for row in db.scalars(query)]


def _pending_submission(db, submission_id: int) -> Submission:
    # Lock before reading so two officers cannot register the same request.
    db.execute(text("BEGIN IMMEDIATE"))
    row = db.get(Submission, submission_id)
    if not row or row.status != "submitted":
        raise ValueError("This submission is no longer waiting for officer review.")
    return row


def update_submission_status(submission_id: int, status: str, officer_note: str) -> dict:
    """Return a submission to the customer for corrections."""
    if status != "needs_information" or len(officer_note.strip()) < 5:
        raise ValueError("A note of at least five characters is required.")
    with SessionLocal.begin() as db:
        row = _pending_submission(db, submission_id)
        row.status = status
        row.officer_note = officer_note.strip()
        return _as_dict(row)


def _submission_as_claim(submission: dict[str, Any]) -> dict[str, Any]:
    """Adapt an officer-registered submission to the existing assessment schema."""
    return {
        "claim_id": submission["claim_id"],
        "policy_number": submission["policy_number"],
        "incident_date": submission["incident_date"],
        "claim_status": "registered",
        "vehicle_type": submission["vehicle_type"],
        "damage_type": submission["damage_type"],
        "severity": submission["severity"],
        "reported_description": submission["description"],
        "claimed_amount": submission["claimed_amount"],
        "assigned_team": "motor_assessment",
        "evidence_present": submission["evidence_present"],
        "evidence_missing": submission["evidence_missing"],
        "record_source": "registered_claims",
        "customer_id": submission["customer_id"],
    }


def register_submission(submission_id: int, officer_note: str) -> dict[str, Any]:
    """Register a manually checked submission so the existing review graph can run."""
    if len(officer_note.strip()) < 5:
        raise ValueError("Add a short officer note before registration.")
    seed_claims = load_json("structured_data/claims.json")
    with SessionLocal.begin() as db:
        row = _pending_submission(db, submission_id)
        if row.evidence_missing:
            labels = ", ".join(EVIDENCE_OPTIONS[item] for item in row.evidence_missing)
            raise ValueError(f"Cannot register yet: required evidence is missing ({labels}).")

        # Seeded and newly registered claims share the same ID sequence.
        ids = [claim["claim_id"] for claim in seed_claims]
        ids.extend(db.scalars(select(Submission.claim_id).where(Submission.claim_id.is_not(None))))
        last = max((int(value.split("-")[1]) for value in ids), default=1000)
        row.claim_id = f"CLM-{last + 1:04d}"
        row.status = "registered"
        row.officer_note = officer_note.strip()
        return _submission_as_claim(_as_dict(row))


def list_registered_claims(customer_id: str | None = None) -> list[dict]:
    rows = list_submissions("registered", customer_id)
    return [_submission_as_claim(row) for row in reversed(rows)]


def get_registered_claim(claim_id: str, customer_id: str | None = None) -> dict | None:
    query = select(Submission).filter_by(claim_id=claim_id, status="registered")
    if customer_id:
        query = query.filter_by(customer_id=customer_id)
    with SessionLocal() as db:
        row = db.scalar(query)
        return _submission_as_claim(_as_dict(row)) if row else None


def registered_policy_numbers(customer_id: str) -> list[str]:
    query = select(Submission.policy_number).filter_by(status="registered", customer_id=customer_id)
    with SessionLocal() as db:
        return sorted(set(db.scalars(query)))
