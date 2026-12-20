"""Assessment, reviewer decisions and case audit endpoints."""

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Path
from langgraph.types import Command

from knowledge_hub.claims.assessment_graph import build_assessment_graph
from knowledge_hub.claims.checkpoints import get_checkpointer
from knowledge_hub.api.auth import require_roles
from knowledge_hub.data.reviews import (
    ReviewAlreadyDecided,
    review_audit_for_claim,
    pending_reviews,
    review_audit,
    validate_decision,
)
from knowledge_hub.schemas import (
    AssessmentRequest,
    AssessmentResponse,
    CaseAuditResponse,
    ReviewDecisionRequest,
    ReviewDecisionResponse,
)

ClaimId = Annotated[str, Path(pattern=r"^CLM-\d+$", max_length=32)]

router = APIRouter()
graph = build_assessment_graph(checkpointer=get_checkpointer())


@router.post("/claims/{claim_id}/preliminary-assessment", response_model=AssessmentResponse)
def preliminary_assessment(
    claim_id: ClaimId,
    request: AssessmentRequest,
    _user: dict = Depends(require_roles("claims_officer", "claims_reviewer")),
) -> AssessmentResponse:
    """Run the assessment graph and pause at the human-review interrupt."""
    # A unique thread lets the reviewer continue the same assessment later.
    execution_id = request.execution_id or str(uuid4())
    config = {"configurable": {"thread_id": execution_id}}
    if graph.get_state(config).values:
        raise HTTPException(status_code=409, detail="Execution ID already in use.")
    initial = {"claim_id": claim_id, "execution_id": execution_id}
    review_id = pending_reviews().get(claim_id)
    if not review_id:
        reviews = review_audit_for_claim(claim_id)["reviews"]
        latest = reviews[-1]["review_id"] if reviews else None
        if latest != request.previous_review_id:
            raise HTTPException(409, "Refresh the claim and confirm reassessment of the latest review.")
    elif request.previous_review_id:
        raise HTTPException(409, "A new review is already pending. Refresh the claim.")
    if request.pending_review_id and request.pending_review_id != review_id:
        raise HTTPException(status_code=409, detail="Review queue changed. Refresh before opening.")
    if review_id:
        saved = review_audit(review_id)
        if saved["decisions"]:
            raise HTTPException(status_code=409, detail="Review already decided. Refresh the queue.")
        # Open the officer's paused thread when its checkpoint is still available.
        if request.pending_review_id:
            prefix = f"assessment-{claim_id}-"
            thread = saved["idempotency_key"].removeprefix(prefix)
            snapshot = graph.get_state({"configurable": {"thread_id": thread}})
            if snapshot.next and snapshot.values.get("review_request", {}).get("review_id") == review_id:
                return AssessmentResponse(**snapshot.values, paused_for_review=True)

        # Preserve the original evidence even if the index changed or a checkpoint was lost.
        initial["review_request"] = {
            "review_id": review_id,
            "request": saved["request"],
            "idempotency_key": saved["idempotency_key"],
            "created_at": saved["created_at"],
            "reused": True,
        }
    state = graph.invoke(initial, config)
    if not state.get("claim"):
        raise HTTPException(
            status_code=404, detail=state.get("error", {"error_code": "CLAIM_NOT_FOUND"})
        )
    return AssessmentResponse(
        claim_id=claim_id,
        execution_id=execution_id,
        status=state.get("status", ""),
        paused_for_review=bool(state.get("__interrupt__")),
        report=state.get("report"),
        review_request=state.get("review_request"),
        events=state.get("events", []),
    )


@router.post("/reviews/{review_id}/decision", response_model=ReviewDecisionResponse)
def submit_review_decision(
    review_id: int,
    request: ReviewDecisionRequest,
    user: dict = Depends(require_roles("claims_reviewer")),
) -> ReviewDecisionResponse:
    """Resume the same saved graph thread with one validated reviewer choice."""
    config = {"configurable": {"thread_id": request.execution_id}}
    # Check the review ID before resuming a saved workflow.
    snapshot = graph.get_state(config)
    expected_review = snapshot.values.get("review_request", {}).get("review_id")
    if expected_review != review_id or not snapshot.next:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "REVIEW_NOT_FOUND",
                "message": "No paused workflow matches this review ID",
            },
        )
    decision = request.model_dump(exclude={"execution_id"})
    decision["reviewer_id"] = user["username"]
    try:
        validate_decision(**decision)
        state = graph.invoke(Command(resume=decision), config)
    except ReviewAlreadyDecided as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return ReviewDecisionResponse(
        review_id=review_id,
        execution_id=request.execution_id,
        status=state.get("status", ""),
        reviewer_decision=state.get("reviewer_decision", {}),
        audit=state.get("audit", {}),
        events=state.get("events", []),
    )


@router.get("/cases/{claim_id}/audit", response_model=CaseAuditResponse)
def case_audit(
    claim_id: ClaimId,
    _user: dict = Depends(require_roles("claims_officer", "claims_reviewer")),
) -> CaseAuditResponse:
    """Review request and decision timeline for a synthetic case ID."""
    # Reading the audit does not restart the assessment.
    return CaseAuditResponse(**review_audit_for_claim(claim_id))
