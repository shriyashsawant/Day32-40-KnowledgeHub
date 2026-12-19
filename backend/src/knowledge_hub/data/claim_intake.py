"""Customer submissions and officer registration in the shared SQLite database."""

from typing import Any

from sqlalchemy import select, text

from knowledge_hub.data.claims_data import load_json
from knowledge_hub.data.database import SessionLocal
from knowledge_hub.data.intake_rules import (
    EVIDENCE_OPTIONS,
    check_evidence,
    require_complete_evidence,
    validate_submission,
)
from knowledge_hub.data.models import ClaimEvent, Submission

CUSTOMERS = ["customer-1001", "customer-1002"]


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


def _submission_as_claim(row: Submission) -> dict[str, Any]:
    """Read the ORM fields needed by the claim screens, tools and assessment."""
    return {
        "claim_id": row.claim_id,
        "submission_id": row.id,
        "policy_number": row.policy_number,
        "incident_date": row.incident_date,
        "claim_status": row.status,
        "vehicle_type": row.vehicle_type,
        "damage_type": row.damage_type,
        "severity": row.severity,
        "reported_description": row.description,
        "claimed_amount": row.claimed_amount,
        "assigned_team": "motor_assessment",
        "evidence_present": row.evidence_present,
        "evidence_missing": row.evidence_missing,
        "record_source": "registered_claims",
        "customer_id": row.customer_id,
    }


def register_submission(submission_id: int, officer_note: str) -> dict[str, Any]:
    """Register a manually checked submission so the existing review graph can run."""
    if len(officer_note.strip()) < 5:
        raise ValueError("Add a short officer note before registration.")
    seed_claims = load_json("structured_data/claims.json")
    with SessionLocal.begin() as db:
        row = _pending_submission(db, submission_id)
        require_complete_evidence(row.evidence_missing)

        # Seeded and newly registered claims share the same ID sequence.
        ids = [claim["claim_id"] for claim in seed_claims]
        ids.extend(db.scalars(select(Submission.claim_id).where(Submission.claim_id.is_not(None))))
        last = max((int(value.split("-")[1]) for value in ids), default=1000)
        row.claim_id = f"CLM-{last + 1:04d}"
        row.status = "registered"
        row.officer_note = officer_note.strip()
        db.add(ClaimEvent(submission_id=row.id, event="Registered " + row.claim_id))
        return _submission_as_claim(row)


def list_registered_claims(customer_id: str | None = None) -> list[dict]:
    """Return registered claims in submission order, optionally for one customer."""
    query = select(Submission).filter_by(status="registered").order_by(Submission.id)
    if customer_id is not None:
        query = query.filter_by(customer_id=customer_id)
    with SessionLocal() as db:
        return [_submission_as_claim(row) for row in db.scalars(query)]


def get_registered_claim(claim_id: str, customer_id: str | None = None) -> dict | None:
    """Read one registered claim within the caller's customer scope."""
    query = select(Submission).filter_by(claim_id=claim_id, status="registered")
    if customer_id is not None:
        query = query.filter_by(customer_id=customer_id)
    with SessionLocal() as db:
        row = db.scalar(query)
        return _submission_as_claim(row) if row else None


def registered_policy_numbers(customer_id: str) -> list[str]:
    query = select(Submission.policy_number).filter_by(status="registered", customer_id=customer_id)
    with SessionLocal() as db:
        return sorted(set(db.scalars(query)))


def assign_customer(submission_id: int, customer_id: str) -> None:
    """An officer can assign a legacy request only once."""
    if customer_id not in CUSTOMERS:
        raise ValueError("Select a demo customer.")
    with SessionLocal.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        row = db.get(Submission, submission_id)
        if not row or row.customer_id != "unassigned":
            raise ValueError("Request unavailable or already assigned. Refresh the list.")
        row.customer_id = customer_id
        db.add(ClaimEvent(submission_id=row.id, event="Customer assigned", note=customer_id))
