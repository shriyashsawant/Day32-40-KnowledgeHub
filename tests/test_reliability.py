"""Test bounded retries, safe progress, and review idempotency locally."""

import asyncio

import pytest

from knowledge_hub.claims import assessment_progress as progress
from knowledge_hub.data import review_records as reviews
from knowledge_hub.retrieve import retries_and_fallbacks as reliability


def test_retry_succeeds_after_one_timeout():
    calls = {"count": 0}

    async def operation():
        calls["count"] += 1
        if calls["count"] == 1:
            raise TimeoutError("temporary timeout")
        return "ok"

    async def no_wait(_seconds):
        return None

    result = asyncio.run(reliability.run_with_retry(operation, base_delay=0, sleep=no_wait))
    assert result == "ok"
    assert calls["count"] == 2


def test_validation_error_is_not_retried():
    calls = {"count": 0}

    async def operation():
        calls["count"] += 1
        raise ValueError("bad request")

    with pytest.raises(ValueError):
        asyncio.run(reliability.run_with_retry(operation, base_delay=0))
    assert calls["count"] == 1


def test_retry_stops_after_two_retries():
    calls = {"count": 0}

    async def operation():
        calls["count"] += 1
        raise TimeoutError("still unavailable")

    async def no_wait(_seconds):
        return None

    with pytest.raises(TimeoutError):
        asyncio.run(reliability.run_with_retry(operation, base_delay=0, sleep=no_wait))
    assert calls["count"] == 3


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
    assert (
        list(progress.stream_assessment_progress("CLM-1004", "run-1", ["claim_loaded", "completed"]))[
            -1
        ]["event"]
        == "completed"
    )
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


def test_citation_fallback_is_clear():
    citation = {"source": "POL-001", "section": "Coverage"}
    result = reliability.citation_fallback([citation], TimeoutError())
    assert result["generation_available"] is False
    assert result["citations"] == [citation]


def test_older_pending_review_cannot_reappear_or_override_latest_decision():
    from knowledge_hub.data.database_models import ReviewRequest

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
