"""Authenticated customer intake and officer registration writes."""

from fastapi import APIRouter, Depends, HTTPException, Path

from knowledge_hub.api.auth import require_customer, require_officer
from knowledge_hub.data.claim_intake import (
    CUSTOMERS,
    register_submission,
    submit_claim,
    update_submission_status,
)
from knowledge_hub.data.claim_timeline import customer_response
from knowledge_hub.schemas import ClaimSubmissionRequest, CustomerResponseRequest, OfficerIntakeRequest

router = APIRouter(tags=["claim intake"])


@router.post("/submissions")
def create_submission(
    request: ClaimSubmissionRequest,
    _user: dict = Depends(require_customer),
) -> dict:
    """Create or resubmit a customer request through the API boundary."""
    if request.customer_id not in CUSTOMERS:
        raise HTTPException(403, "Unknown demo customer profile.")
    try:
        return submit_claim(
            policy_number=request.policy_number,
            incident_date=request.incident_date,
            vehicle_type=request.vehicle_type,
            damage_type=request.damage_type,
            severity=request.severity,
            description=request.description,
            claimed_amount=request.claimed_amount,
            evidence_present=request.evidence_present,
            submission_id=request.submission_id,
            customer_id=request.customer_id,
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.post("/submissions/{submission_id}/register")
def register_customer_submission(
    request: OfficerIntakeRequest,
    submission_id: int = Path(gt=0),
    _user: dict = Depends(require_officer),
) -> dict:
    """Register a complete request as a claim; officer permissions are server checked."""
    try:
        return register_submission(submission_id, request.officer_note)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/submissions/{submission_id}/hold")
def hold_customer_submission(
    request: OfficerIntakeRequest,
    submission_id: int = Path(gt=0),
    _user: dict = Depends(require_officer),
) -> dict:
    """Return a request to its customer with an officer note."""
    try:
        return update_submission_status(submission_id, "needs_information", request.officer_note)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/claims/{claim_id}/customer-response")
def record_customer_response(
    request: CustomerResponseRequest,
    claim_id: str = Path(pattern=r"^CLM-\d+$", max_length=32),
    _user: dict = Depends(require_customer),
) -> dict:
    """Record a customer's reply to an open information request."""
    if request.customer_id not in CUSTOMERS:
        raise HTTPException(403, "Unknown demo customer profile.")
    try:
        customer_response(claim_id, request.review_id, request.customer_id, request.reply)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return {"ok": True}
