"""Combine intake events and recorded decisions without copying review data."""

from sqlalchemy import select, text

from knowledge_hub.data.database import SessionLocal
from knowledge_hub.data.database_models import ClaimEvent, ReviewDecision, ReviewRequest, Submission
from knowledge_hub.data.review_records import review_audit_for_claim


def customer_response(claim_id: str, review_id: int, customer_id: str, reply: str):
    """Accept one reply from the owner for the latest information request."""
    if not 1 <= len(reply.strip()) <= 2000:
        raise ValueError("Enter a response of up to 2,000 characters.")
    with SessionLocal.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        row = db.scalar(select(Submission).filter_by(claim_id=claim_id, status="registered"))
        if not row or row.customer_id != customer_id or customer_id == "unassigned":
            raise ValueError("This claim is unavailable.")
        latest = db.scalar(select(ReviewRequest.id).where(
            ReviewRequest.payload["claim_id"].as_string() == claim_id
        ).order_by(ReviewRequest.id.desc()))
        decision = db.scalar(select(ReviewDecision).filter_by(review_id=review_id))
        if (latest != review_id or not decision or decision.decision != "request_more_information"
                or db.scalar(select(ClaimEvent.id).filter_by(review_id=review_id))):
            raise ValueError("This request is no longer open. Refresh your claims.")
        db.add(ClaimEvent(submission_id=row.id, review_id=review_id,
                          event="Information received", note=reply.strip()))


def timeline(claim_id=None, submission_id=None, customer_id=None):
    """Return dated, customer-visible events and the latest review number."""
    events = []
    legacy_event = None
    with SessionLocal() as db:
        row = None
        if submission_id is not None:
            row = db.get(Submission, submission_id)
        elif claim_id:
            row = db.scalar(select(Submission).filter_by(claim_id=claim_id))
        if customer_id is not None and (not row or row.customer_id != customer_id or customer_id == "unassigned"):
            raise ValueError("This request is unavailable.")
        if row:
            claim_id = row.claim_id
            events.append((row.created_at, "Request submitted", ""))
            for item in db.scalars(select(ClaimEvent).filter_by(submission_id=row.id)):
                events.append((item.created_at, item.event, item.note))
            if claim_id and not any(label.startswith("Registered ") for _, label, _ in events):
                legacy_event = ("", "Registered " + claim_id, "")
            if row.status == "needs_information" and not any(label == "Officer requested information" for _, label, _ in events):
                legacy_event = ("", "Officer requested information", row.officer_note or "")
    latest = None
    if claim_id:
        for review in review_audit_for_claim(claim_id)["reviews"]:
            latest = review["review_id"]
            events.append((review["created_at"], f"Sent for review #{latest}", ""))
            for decision in review["decisions"]:
                events.append((decision["created_at"], decision["new_status"].replace("_", " ").capitalize(),
                               ", ".join(decision["missing_items"] or [])))
    events.sort(key=lambda item: item[0])
    if legacy_event:
        events.insert(1, legacy_event)
    return events, latest
