"""Customer submissions and officer registration in the shared SQLite database."""

from typing import Any

from sqlalchemy import select, text

from knowledge_hub.data.claims_data import claim_from_submission
from knowledge_hub.data.database import SessionLocal
from knowledge_hub.data.intake_rules import (
    EVIDENCE_OPTIONS,
    check_evidence,
    require_complete_evidence,
    validate_submission,
)
from knowledge_hub.data.models import Claim, ClaimEvent, Submission

CUSTOMERS = ["customer-1001", "customer-1002"]

# Small, explicit fixtures for the two selectable demo customer profiles.
# Each listed policy is tied to the vehicle type used by that demo asset.
DEMO_CUSTOMER_ASSETS = {
    "customer-1001": [
        {"policy_number": "POLICY-5001", "vehicle_type": "sedan"},
        {"policy_number": "POLICY-5004", "vehicle_type": "hatchback"},
    ],
    "customer-1002": [
        {"policy_number": "POLICY-5003", "vehicle_type": "SUV"},
        {"policy_number": "POLICY-5010", "vehicle_type": "sedan"},
    ],
}


def customer_assets(customer_id: str) -> list[dict[str, str]]:
    """Return the demo policies and vehicle types linked to one profile."""
    return [dict(asset) for asset in DEMO_CUSTOMER_ASSETS.get(customer_id, [])]


def customer_asset(customer_id: str, policy_number: str) -> dict[str, str] | None:
    """Find the demo vehicle/policy link submitted by one customer profile."""
    return next(
        (asset for asset in DEMO_CUSTOMER_ASSETS.get(customer_id, [])
         if asset["policy_number"] == policy_number),
        None,
    )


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
    if customer_id not in CUSTOMERS:
        raise ValueError("Select a demo customer before submitting a request.")
    asset = customer_asset(customer_id, policy_number)
    if asset is None:
        raise ValueError("That policy is not linked to this demo customer profile.")
    if vehicle_type != asset["vehicle_type"]:
        raise ValueError("Vehicle type does not match the vehicle linked to this policy.")
    incident = validate_submission(
        policy_number, incident_date, vehicle_type, damage_type, severity, description, claimed_amount
    )
    present, missing = check_evidence(damage_type, evidence_present)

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
        row.incident_date = incident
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
        if submission_id is not None:
            db.add(ClaimEvent(submission_id=row.id, event="Request resubmitted"))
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


def get_registered_submission(claim_id: str) -> dict | None:
    """Read the original intake row, including its officer note, by claim ID."""
    query = select(Submission).filter_by(claim_id=claim_id, status="registered")
    with SessionLocal() as db:
        row = db.scalar(query)
        return _as_dict(row) if row else None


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
        db.add(ClaimEvent(submission_id=row.id, event="Officer requested information", note=row.officer_note))
        return _as_dict(row)


def register_submission(submission_id: int, officer_note: str) -> dict[str, Any]:
    """Register a manually checked submission so the existing review graph can run."""
    if len(officer_note.strip()) < 5:
        raise ValueError("Add a short officer note before registration.")
    with SessionLocal.begin() as db:
        row = _pending_submission(db, submission_id)
        require_complete_evidence(row.evidence_missing)

        # Seeded and newly registered claims share the same ID sequence.
        ids = db.scalars(select(Claim.claim_id))
        last = max((int(value.split("-")[1]) for value in ids), default=1000)
        row.claim_id = f"CLM-{last + 1:04d}"
        row.status = "registered"
        row.officer_note = officer_note.strip()
        db.add(ClaimEvent(submission_id=row.id, event="Registered " + row.claim_id))
        claim = claim_from_submission(row)
        db.add(claim)
        return claim.as_dict()
