from sqlalchemy import func, select, text

from knowledge_hub.data.database import SessionLocal
from knowledge_hub.data.models import ClaimEvent, ReviewDecision, ReviewRequest


def _latest_review_ids():
    """Older review attempts remain in history even when they have no decision."""
    return select(func.max(ReviewRequest.id)).group_by(ReviewRequest.payload["claim_id"].as_string())


def create_review_request(idempotency_key, claim_id, recommendation, rationale, evidence, report=None):
    """Reuse an identical outstanding review, even across browser sessions."""
    if not idempotency_key.strip() or not claim_id.strip():
        raise ValueError("idempotency key and claim ID are required")
    payload = {
        "claim_id": claim_id,
        "recommendation": recommendation,
        "rationale": rationale,
        "evidence": evidence,
    }
    if report is not None:
        payload["report"] = report
    with SessionLocal.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        row = db.scalar(select(ReviewRequest).filter_by(idempotency_key=idempotency_key))
        if row and row.payload != payload:
            raise ValueError("idempotency key was already used for a different request")
        if row is None:
            decided = select(ReviewDecision.review_id)
            row = db.scalar(
                select(ReviewRequest)
                .where(
                    ReviewRequest.payload["claim_id"].as_string() == claim_id,
                    ReviewRequest.id.in_(_latest_review_ids()),
                    ReviewRequest.id.not_in(decided),
                )
                .order_by(ReviewRequest.id.desc())
            )
        if row and row.payload != payload:
            raise ValueError(f"Claim {claim_id} already has a different pending review.")
        reused = row is not None
        if not reused:
            row = ReviewRequest(idempotency_key=idempotency_key, payload=payload)
            db.add(row)
            db.flush()
        return {
            "review_id": row.id,
            "idempotency_key": row.idempotency_key,
            "created_at": row.created_at,
            "request": row.payload,
            "reused": reused,
        }


class ReviewAlreadyDecided(ValueError):
    """Another session has already recorded this decision."""


def validate_decision(decision, reviewer_id, reason, new_recommendation=None, missing_items=None):
    """Check the reviewer's identity, reason and decision-specific fields."""
    if decision not in {"approve", "override", "request_more_information"}:
        raise ValueError("decision must be approve, override, or request_more_information")
    if not reviewer_id.strip() or len(reason.strip()) < 10:
        raise ValueError("reviewer_id is required and reason must contain at least 10 characters")
    if decision == "override" and not (new_recommendation and new_recommendation.strip()):
        raise ValueError("override requires new_recommendation")
    if decision == "request_more_information" and not any(item.strip() for item in missing_items or []):
        raise ValueError("request_more_information requires missing_items")


def record_review_decision(
    review_id: int,
    decision: str,
    reviewer_id: str,
    reason: str,
    new_recommendation: str | None = None,
    missing_items: list[str] | None = None,
) -> dict:
    """Save one decision for the latest pending review in a single transaction."""
    validate_decision(decision, reviewer_id, reason, new_recommendation, missing_items)
    statuses = {
        "approve": "approved_for_progression",
        "override": "overridden_for_progression",
        "request_more_information": "more_information_requested",
    }
    with SessionLocal.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        original = db.get(ReviewRequest, review_id)
        if not original:
            raise ValueError(f"Review {review_id} was not found")
        if db.scalar(select(ReviewDecision).filter_by(review_id=review_id)):
            raise ReviewAlreadyDecided("This review already has a decision.")
        if not db.scalar(select(ReviewRequest.id).where(
            ReviewRequest.id == review_id, ReviewRequest.id.in_(_latest_review_ids())
        )):
            raise ReviewAlreadyDecided("A newer review has replaced this one.")
        row = ReviewDecision(
            review_id=review_id,
            decision=decision,
            reviewer_id=reviewer_id,
            reason=reason,
            previous_status="awaiting_review",
            new_status=statuses[decision],
            new_recommendation=new_recommendation,
            missing_items=missing_items or [],
        )
        db.add(row)
        db.flush()
        return {
            **_decision_fields(row),
            "review_id": review_id,
            "decision_id": row.id,
            "original_request": original.payload,
        }


def _decision_fields(row):
    """Expose decision details for the review response and audit history."""
    return {
        "decision": row.decision,
        "reviewer_id": row.reviewer_id,
        "reason": row.reason,
        "previous_status": row.previous_status,
        "new_status": row.new_status,
        "created_at": row.created_at,
        "new_recommendation": row.new_recommendation,
        "missing_items": row.missing_items,
    }


def review_audit(review_id: int) -> dict:
    """Show one original recommendation and its recorded decision history."""
    with SessionLocal() as db:
        row = db.get(ReviewRequest, review_id)
        if not row:
            return {"ok": False, "error_code": "REVIEW_NOT_FOUND"}
        decisions = select(ReviewDecision).filter_by(review_id=review_id).order_by(ReviewDecision.id)
        return {
            "ok": True,
            "review_id": row.id,
            "idempotency_key": row.idempotency_key,
            "request": row.payload,
            "created_at": row.created_at,
            "decisions": [_decision_fields(item) for item in db.scalars(decisions)],
        }


def review_audit_for_claim(claim_id: str) -> dict:
    """Return every review for the selected claim in creation order."""
    query = (
        select(ReviewRequest.id)
        .where(ReviewRequest.payload["claim_id"].as_string() == claim_id)
        .order_by(ReviewRequest.id)
    )
    with SessionLocal() as db:
        ids = list(db.scalars(query))
    return {"ok": True, "claim_id": claim_id, "reviews": [review_audit(i) for i in ids]}


def reviewed_claim_ids() -> list[str]:
    """Claims actually sent for review, including those with a recorded decision."""
    claim_id = ReviewRequest.payload["claim_id"].as_string()
    with SessionLocal() as db:
        return list(db.scalars(select(claim_id).distinct().order_by(claim_id)))


def pending_reviews() -> dict[str, int]:
    """Return the newest undecided review ID for each claim, across browser sessions."""
    query = (
        select(ReviewRequest.payload["claim_id"].as_string(), ReviewRequest.id)
        .where(ReviewRequest.id.in_(_latest_review_ids()),
               ReviewRequest.id.not_in(select(ReviewDecision.review_id)))
        .order_by(ReviewRequest.id)
    )
    with SessionLocal() as db:
        return dict(db.execute(query).all())


def latest_review_statuses(claim_ids: list[str]) -> dict[str, str]:
    """Read the latest workflow status for the claims visible on this dashboard."""
    if not claim_ids:
        return {}
    claim = ReviewRequest.payload["claim_id"].as_string()
    query = (
        select(claim, ReviewDecision.new_status, ClaimEvent.id)
        .outerjoin(ClaimEvent, ClaimEvent.review_id == ReviewRequest.id)
        .outerjoin(ReviewDecision, ReviewDecision.review_id == ReviewRequest.id)
        .where(claim.in_(claim_ids), ReviewRequest.id.in_(_latest_review_ids()))
    )
    with SessionLocal() as db:
        statuses = {}
        for claim_id, decision, reply_id in db.execute(query):
            if reply_id is not None:
                statuses[claim_id] = "information_received"
            else:
                statuses[claim_id] = decision or "awaiting_review"
        return statuses
