import pytest

from knowledge_hub.claims import progress
from knowledge_hub.data import reviews


def test_progress_events_are_safe_and_ordered():
    events = progress.assessment_progress(
        "CLM-1004", "run-1", ["claim_loaded", "policy_checked", "review_required", "completed"]
    )
    assert [event["event"] for event in events] == [
        "claim_loaded",
        "policy_checked",
        "review_required",
        "completed",
    ]
    assert all(event["claim_id"] == "CLM-1004" and "timestamp" in event for event in events)
    with pytest.raises(ValueError):
        progress.progress_event("chain_of_thought", "CLM-1004", "run-1", "hidden")
    with pytest.raises(ValueError):
        progress.assessment_progress("CLM-1004", "run-1", ["failed", "completed"])


def test_review_request_idempotency():
    first = reviews.create_review_request(
        "key-1", "CLM-1004", "needs_review", "Synthetic policy needs inspection", ["POL-001"]
    )
    replay = reviews.create_review_request(
        "key-1", "CLM-1004", "needs_review", "Synthetic policy needs inspection", ["POL-001"]
    )
    assert first["review_id"] == replay["review_id"]
    assert first["reused"] is False
    assert replay["reused"] is True
    with pytest.raises(ValueError):
        reviews.create_review_request("key-1", "CLM-1004", "approve", "Different request payload", [])


def test_identical_pending_review_is_reused_across_sessions():
    first = reviews.create_review_request(
        "session-one",
        "CLM-1004",
        "human_review",
        "Synthetic policy needs inspection",
        ["POL-001:Coverage"],
    )
    replay = reviews.create_review_request(
        "session-two",
        "CLM-1004",
        "human_review",
        "Synthetic policy needs inspection",
        ["POL-001:Coverage"],
    )

    assert replay["review_id"] == first["review_id"]
    assert replay["reused"] is True
    assert len(reviews.review_audit_for_claim("CLM-1004")["reviews"]) == 1


def test_completed_review_allows_a_new_request_for_same_claim():
    first = reviews.create_review_request(
        "session-one",
        "CLM-1004",
        "human_review",
        "Synthetic policy needs inspection",
        ["POL-001:Coverage"],
    )
    reviews.record_review_decision(
        first["review_id"], "approve", "reviewer-1", "Approved for progression."
    )
    second = reviews.create_review_request(
        "session-two",
        "CLM-1004",
        "human_review",
        "Synthetic policy needs inspection",
        ["POL-001:Coverage"],
    )

    assert second["review_id"] != first["review_id"]
    assert second["reused"] is False


def test_older_pending_review_cannot_reappear_or_override_latest_decision():
    from knowledge_hub.data.models import ReviewRequest

    old = reviews.create_review_request("old", "CLM-1004", "human_review", "Original", [])
    with reviews.SessionLocal.begin() as db:
        newer = ReviewRequest(idempotency_key="newer", payload=old["request"])
        db.add(newer)
        db.flush()
        latest = newer.id
    assert reviews.pending_reviews() == {"CLM-1004": latest}
    with pytest.raises(reviews.ReviewAlreadyDecided):
        reviews.record_review_decision(old["review_id"], "approve", "reviewer", "Old report rejected.")
    reviews.record_review_decision(latest, "approve", "reviewer", "Current report approved.")
    assert not reviews.pending_reviews()
    assert len(reviews.review_audit_for_claim("CLM-1004")["reviews"]) == 2
    fresh = reviews.create_review_request("fresh", "CLM-1004", "human_review", "Updated", [])
    assert fresh["review_id"] > latest
