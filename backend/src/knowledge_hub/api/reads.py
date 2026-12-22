"""Authenticated read endpoints used by the Streamlit pages."""

from fastapi import APIRouter, Depends, HTTPException

from knowledge_hub.api.auth import current_user, require_officer, require_reviewer
from knowledge_hub.api.cases import include_checkpoint_reports
from knowledge_hub.claims.claims_service import lookup_policy_coverage
from knowledge_hub.claims.estimates import calculate_estimate
from knowledge_hub.data.chat_history import list_sessions, load_messages
from knowledge_hub.data.claim_intake import (
    CUSTOMERS,
    EVIDENCE_OPTIONS,
    customer_assets,
    get_registered_submission,
    list_submissions,
)
from knowledge_hub.data.claim_timeline import timeline
from knowledge_hub.data.claims_data import get_all_claims, get_claim, load_json, list_policy_numbers, get_policy
from knowledge_hub.data.dashboard import dashboard_records
from knowledge_hub.data.reviews import (
    latest_review_statuses,
    pending_reviews,
    review_audit_for_claim,
    reviewed_claim_ids,
)

router = APIRouter(tags=["workspace reads"])


@router.get("/dashboard")
def dashboard(customer_id: str | None = None, user: dict = Depends(current_user)) -> dict:
    """Return only the claims and requests visible to the authenticated role."""
    if user["role"] == "customer":
        if customer_id not in CUSTOMERS:
            raise HTTPException(403, "Choose a valid demo customer profile.")
    else:
        customer_id = None
    return {"records": dashboard_records(user["role"], customer_id)}


@router.get("/intake/options")
def intake_options(customer_id: str | None = None, user: dict = Depends(current_user)) -> dict:
    """Return the policy and evidence choices needed by customer/officer forms."""
    if user["role"] not in {"customer", "claims_officer"}:
        raise HTTPException(403, "Customer or officer access required.")
    if user["role"] == "customer":
        if customer_id not in CUSTOMERS:
            raise HTTPException(403, "Choose a valid demo customer profile.")
        assets = customer_assets(customer_id)
        policy_numbers = [asset["policy_number"] for asset in assets]
    else:
        assets = []
        policy_numbers = list_policy_numbers()
    return {
        "policy_numbers": policy_numbers,
        "assets": assets,
        "rate_card": load_json("structured_data/rate_card.json"),
        "evidence_options": EVIDENCE_OPTIONS,
    }


@router.get("/submissions")
def submissions(
    status: str | None = None,
    customer_id: str | None = None,
    user: dict = Depends(current_user),
) -> dict:
    """Return customer-owned requests or the officer's selected queue."""
    if user["role"] == "customer":
        if customer_id not in CUSTOMERS:
            raise HTTPException(403, "Choose a valid demo customer profile.")
    elif user["role"] == "claims_officer":
        customer_id = None
    else:
        raise HTTPException(403, "Customer or officer access required.")
    return {"submissions": list_submissions(status=status, customer_id=customer_id)}


@router.get("/policies/{policy_number}/check")
def policy_check(
    policy_number: str,
    incident_date: str,
    damage_type: str,
    _user: dict = Depends(require_officer),
) -> dict:
    """Return policy wording data and the deterministic preliminary policy check."""
    policy = get_policy(policy_number)
    if policy is None:
        raise HTTPException(404, "Policy not found.")
    return {
        "policy": policy,
        "coverage": lookup_policy_coverage(policy_number, incident_date, damage_type),
    }


@router.get("/claims/records")
def claim_records(_user: dict = Depends(require_officer)) -> dict:
    """Return the claim list used by the officer's Claim records page."""
    return {"claims": get_all_claims()}


@router.get("/claims/{claim_id}/record")
def claim_record(claim_id: str, _user: dict = Depends(require_officer)) -> dict:
    """Return one claim and deterministic coverage/estimate results."""
    claim = get_claim(claim_id)
    if claim is None:
        raise HTTPException(404, "Claim not found.")
    submission = get_registered_submission(claim_id)
    audit = include_checkpoint_reports(review_audit_for_claim(claim_id))
    return {
        "claim": claim,
        "intake": ({
            "status": submission["status"],
            "officer_note": submission.get("officer_note"),
            "submitted_at": submission.get("created_at"),
        } if submission else None),
        "coverage": lookup_policy_coverage(
            claim["policy_number"], claim["incident_date"], claim["damage_type"]
        ),
        "estimate": calculate_estimate(
            claim["damage_type"], claim["vehicle_type"], claim.get("severity")
        ),
        "pending_review_id": pending_reviews().get(claim_id),
        "latest_status": latest_review_statuses([claim_id]).get(claim_id),
        "review_history": audit.get("reviews", []),
    }


@router.get("/reviews/pending")
def pending_review_queue(_user: dict = Depends(require_reviewer)) -> dict:
    """Return only the latest undecided claims for the reviewer queue."""
    return {"reviews": pending_reviews()}


@router.get("/timeline")
def case_timeline(
    claim_id: str | None = None,
    submission_id: int | None = None,
    customer_id: str | None = None,
    user: dict = Depends(current_user),
) -> dict:
    """Return timeline events after checking role and customer ownership."""
    if claim_id is None and submission_id is None:
        raise HTTPException(422, "Provide a claim ID or submission ID.")
    if user["role"] == "customer":
        if customer_id not in CUSTOMERS:
            raise HTTPException(403, "Choose a valid demo customer profile.")
    elif user["role"] == "claims_reviewer":
        if submission_id is not None:
            raise HTTPException(403, "Reviewers can only read timelines for claims sent for review.")
        if not claim_id or claim_id not in reviewed_claim_ids():
            raise HTTPException(404, "No review found for this claim.")
        customer_id = None
    else:
        customer_id = None
    try:
        events, latest = timeline(claim_id, submission_id, customer_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error
    return {
        "events": [{"date": date, "label": label, "note": note} for date, label, note in events],
        "latest_review_id": latest,
    }


@router.get("/chat/sessions")
def chat_sessions(customer_id: str | None = None, user: dict = Depends(current_user)) -> dict:
    """List only sessions owned by this signed-in role/customer profile."""
    if user["role"] == "customer":
        if customer_id not in CUSTOMERS:
            raise HTTPException(403, "Choose a valid demo customer profile.")
        user_id = customer_id
    else:
        user_id = user["role"]
    return {"sessions": list_sessions(user_id)}


@router.get("/chat/sessions/{session_id}/messages")
def chat_messages(
    session_id: str,
    customer_id: str | None = None,
    user: dict = Depends(current_user),
) -> dict:
    """Read a session only when its owner matches the signed-in identity."""
    if user["role"] == "customer":
        if customer_id not in CUSTOMERS:
            raise HTTPException(403, "Choose a valid demo customer profile.")
        user_id = customer_id
    else:
        user_id = user["role"]
    owned_sessions = list_sessions(user_id)
    if not any(row["session_id"] == session_id for row in owned_sessions):
        if any(row["session_id"] == session_id for row in list_sessions()):
            raise HTTPException(404, "Chat session not found.")
        # A fresh session has no database row until its first message is posted.
        return {"messages": []}
    return {"messages": load_messages(session_id)}


@router.get("/cases/reviewed-claims")
def reviewed_cases(_user: dict = Depends(require_reviewer)) -> dict:
    """Return claims that have at least one review request for reviewer history."""
    return {"claim_ids": reviewed_claim_ids()}
