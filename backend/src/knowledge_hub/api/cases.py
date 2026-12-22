from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Path
from langgraph.types import Command

from knowledge_hub.claims.assessment_agents import policy_advisory
from knowledge_hub.claims.assessment_nodes import apply_review_guidance
from knowledge_hub.claims.assessment_graph import build_assessment_graph
from knowledge_hub.claims.checkpoints import get_checkpointer
from knowledge_hub.api.auth import require_staff, require_reviewer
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


def pending_review(claim_id: str, request: AssessmentRequest) -> dict | None:
    """Find the queued review or check that a new assessment is allowed."""
    review_id = pending_reviews().get(claim_id)
    if request.pending_review_id and request.pending_review_id != review_id:
        raise HTTPException(409, "Review queue changed. Refresh before opening.")

    if review_id:
        if request.previous_review_id:
            raise HTTPException(409, "A new review is already pending. Refresh the claim.")
        saved = review_audit(review_id)
        if saved["decisions"]:
            raise HTTPException(409, "Review already decided. Refresh the queue.")
        return saved

    reviews = review_audit_for_claim(claim_id)["reviews"]
    latest = reviews[-1]["review_id"] if reviews else None
    if latest != request.previous_review_id:
        raise HTTPException(409, "Refresh the claim and confirm reassessment of the latest review.")
    return None


def paused_assessment(claim_id: str, saved: dict) -> dict | None:
    """Find the officer's original graph run so the reviewer sees the same report."""
    execution_id = saved["idempotency_key"].removeprefix(f"assessment-{claim_id}-")
    snapshot = graph.get_state({"configurable": {"thread_id": execution_id}})
    review = snapshot.values.get("review_request", {})
    if snapshot.next and review.get("review_id") == saved["review_id"]:
        return snapshot.values
    return None


def include_checkpoint_reports(audit: dict) -> dict:
    """Fill in reports for older review rows that only saved summary fields."""
    for review in audit.get("reviews", []):
        request = review.get("request", {})
        if request.get("report"):
            continue
        prefix = f"assessment-{audit['claim_id']}-"
        key = review.get("idempotency_key", "")
        if not key.startswith(prefix):
            continue
        execution_id = key.removeprefix(prefix)
        try:
            snapshot = graph.get_state({"configurable": {"thread_id": execution_id}})
        except Exception:
            continue
        saved_request = snapshot.values.get("review_request", {})
        if saved_request.get("review_id") == review["review_id"]:
            report = snapshot.values.get("report")
            if report:
                request["report"] = report
    return audit


@router.post("/claims/{claim_id}/preliminary-assessment")
def preliminary_assessment(
    claim_id: ClaimId,
    request: AssessmentRequest,
    user: dict = Depends(require_staff),
) -> AssessmentResponse:
    """Officers start assessments. Reviewers can only open a queued report."""
    if user["role"] == "claims_reviewer" and not request.pending_review_id:
        raise HTTPException(403, "Open an existing review from your queue.")

    execution_id = request.execution_id or str(uuid4())
    config = {"configurable": {"thread_id": execution_id}}
    if graph.get_state(config).values:
        raise HTTPException(409, "Execution ID already in use.")

    saved = pending_review(claim_id, request)
    if saved and request.pending_review_id:
        paused = paused_assessment(claim_id, saved)
        if paused:
            report = dict(paused["report"])
            policy = paused.get("policy_result") or {}
            report.setdefault("coverage_reason", policy.get("reason"))
            advisory = report.get("policy_assessment") or {}
            if (request.retry_policy_advisory and user["role"] == "claims_reviewer"
                    and advisory.get("status") in {"unavailable", "not_configured"}
                    and policy.get("ok") and paused.get("claim")):
                report["policy_assessment"] = policy_advisory(paused["claim"])
                report["advisory_refreshed"] = True
            apply_review_guidance(report)
            return AssessmentResponse(**{**paused, "report": report}, paused_for_review=True)

    initial = {"claim_id": claim_id, "execution_id": execution_id}
    if saved:
        initial["review_request"] = {
            "review_id": saved["review_id"],
            "request": saved["request"],
            "idempotency_key": saved["idempotency_key"],
            "created_at": saved["created_at"],
            "reused": True,
        }

    state = graph.invoke(initial, config)
    if not state.get("claim"):
        raise HTTPException(404, state.get("error", {"error_code": "CLAIM_NOT_FOUND"}))
    return AssessmentResponse(**state, paused_for_review=bool(state.get("__interrupt__")))


@router.post("/reviews/{review_id}/decision")
def submit_review_decision(
    review_id: int,
    request: ReviewDecisionRequest,
    user: dict = Depends(require_reviewer),
) -> ReviewDecisionResponse:
    """Resume the same saved graph thread with one validated reviewer choice."""
    config = {"configurable": {"thread_id": request.execution_id}}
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


@router.get("/cases/{claim_id}/audit")
def case_audit(
    claim_id: ClaimId,
    user: dict = Depends(require_staff),
) -> CaseAuditResponse:
    """Review request and decision timeline for a synthetic case ID."""
    audit = include_checkpoint_reports(review_audit_for_claim(claim_id))
    if user["role"] == "claims_reviewer" and not audit["reviews"]:
        raise HTTPException(404, "No review found for this claim.")
    return CaseAuditResponse.model_validate(audit)
