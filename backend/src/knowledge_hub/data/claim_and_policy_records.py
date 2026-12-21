"""Read claims from SQLite and reference data from the synthetic pack."""

import json
from typing import Any

from sqlalchemy import select, text

from knowledge_hub.config.settings import PROJECT_ROOT
from knowledge_hub.data.database import SessionLocal
from knowledge_hub.data.database_models import Claim, Policy, Submission

DATA_ROOT = PROJECT_ROOT / "data" / "KnowledgeHub_Synthetic_Data_Pack"


def load_json(relative_path: str) -> Any:
    """Read a reference file relative to the data pack."""
    return json.loads((DATA_ROOT / relative_path).read_text(encoding="utf-8"))


def claim_from_submission(row: Submission) -> Claim:
    """Copy the approved intake details into a claim, leaving officer notes private."""
    return Claim(
        claim_id=row.claim_id,
        submission_id=row.id,
        customer_id=row.customer_id,
        policy_number=row.policy_number,
        incident_date=row.incident_date,
        claim_status=row.status,
        vehicle_type=row.vehicle_type,
        damage_type=row.damage_type,
        severity=row.severity,
        reported_description=row.description,
        claimed_amount=row.claimed_amount,
        assigned_team="motor_assessment",
        evidence_present=row.evidence_present,
        evidence_missing=row.evidence_missing,
    )


def initialize_data() -> None:
    """Seed each empty table once, preserving existing claims and policies."""
    with SessionLocal.begin() as db:
        # Streamlit and FastAPI can start at the same time. Only one should import.
        db.execute(text("BEGIN IMMEDIATE"))
        if db.scalar(select(Policy.policy_number).limit(1)) is None:
            for sample in load_json("structured_data/policies.json"):
                db.add(Policy(**sample))

        if db.scalar(select(Claim.claim_id).limit(1)):
            return
        for sample in load_json("structured_data/claims.json"):
            db.add(Claim(**sample))
        for row in db.scalars(select(Submission).filter_by(status="registered")):
            db.add(claim_from_submission(row))


def get_claim(claim_id: str, customer_id: str | None = None) -> dict | None:
    """Find a single claim, restricting customers to their own records."""
    query = select(Claim).filter_by(claim_id=claim_id)
    if customer_id is not None:
        query = query.filter_by(customer_id=customer_id)
    with SessionLocal() as db:
        claim = db.scalar(query)
        return claim.as_dict() if claim else None


def get_all_claims(customer_id: str | None = None) -> list[dict]:
    """Read sample and registered claims with one database query."""
    query = select(Claim).order_by(Claim.claim_id)
    if customer_id is not None:
        query = query.filter_by(customer_id=customer_id)
    with SessionLocal() as db:
        return [claim.as_dict() for claim in db.scalars(query)]


def registered_policy_numbers(customer_id: str) -> list[str]:
    """Only policies linked to this customer's registered claims are visible in chat."""
    query = select(Claim.policy_number).filter_by(customer_id=customer_id).distinct()
    with SessionLocal() as db:
        return list(db.scalars(query))


def get_policy(policy_number: str) -> dict | None:
    """Read the exact policy terms and the ID of its wording PDF."""
    with SessionLocal() as db:
        policy = db.get(Policy, policy_number)
        return policy.as_dict() if policy else None


def list_policy_numbers() -> list[str]:
    """Populate the intake dropdown from SQLite."""
    with SessionLocal() as db:
        return list(db.scalars(select(Policy.policy_number).order_by(Policy.policy_number)))


def policy_document_ids() -> list[str]:
    """Compare each policy wording once without exposing account details."""
    with SessionLocal() as db:
        return list(db.scalars(select(Policy.document_id).distinct()))


def get_claim_scenario(claim_id: str) -> dict | None:
    scenarios = load_json("agent_scenarios/claim_workflow_scenarios.json")
    return next((scenario for scenario in scenarios if scenario["claim_id"] == claim_id), None)
