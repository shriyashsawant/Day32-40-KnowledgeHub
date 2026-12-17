"""Test bounded retries, safe progress, and review idempotency locally."""

# Import asyncio for async retry scenarios.
import asyncio
# Import temporary paths and monkeypatch support from pytest.
import pytest
# Import the reliability helpers under test.
from knowledge_hub.retrieve import reliability


# Confirm one temporary timeout retries once and then returns successfully.
def test_retry_succeeds_after_one_timeout():
    # Keep the operation call count visible to the test.
    calls = {"count": 0}
    # Define one operation that times out only on its first call.
    async def operation():
        calls["count"] += 1
        if calls["count"] == 1:
            raise TimeoutError("temporary timeout")
        return "ok"
    # Avoid real sleeping while retaining the retry path.
    async def no_wait(_seconds):
        return None
    # Run the asynchronous operation through the retry policy.
    result = asyncio.run(reliability.run_with_retry(operation, base_delay=0, sleep=no_wait))
    # Ensure the operation recovered on its second attempt.
    assert result == "ok"
    assert calls["count"] == 2


# Confirm a non-transient input error is never retried.
def test_validation_error_is_not_retried():
    # Track whether the operation is invoked more than once.
    calls = {"count": 0}
    # Raise a non-transient error on every invocation.
    async def operation():
        calls["count"] += 1
        raise ValueError("bad request")
    # Assert the original validation error returns immediately.
    with pytest.raises(ValueError):
        asyncio.run(reliability.run_with_retry(operation, base_delay=0))
    # The operation ran once and did not enter the retry loop.
    assert calls["count"] == 1


# Confirm repeated timeouts stop after the initial call plus two retries.
def test_retry_stops_after_two_retries():
    # Track total calls across the bounded retry attempts.
    calls = {"count": 0}
    # Always raise a transient timeout.
    async def operation():
        calls["count"] += 1
        raise TimeoutError("still unavailable")
    # Replace real backoff waits with immediate completions.
    async def no_wait(_seconds):
        return None
    # The third timeout should be returned to the caller.
    with pytest.raises(TimeoutError):
        asyncio.run(reliability.run_with_retry(operation, base_delay=0, sleep=no_wait))
    # Initial attempt plus two allowed retries equals three total calls.
    assert calls["count"] == 3


# Confirm user-visible progress contains safe fields and allowed names only.
def test_progress_events_are_safe_and_ordered():
    # Build the success path expected by the assessment flow.
    events = reliability.assessment_progress("CLM-1004", "run-1", ["claim_loaded", "policy_checked", "review_required", "completed"])
    # Check event order and required public identifiers.
    assert [event["event"] for event in events] == ["claim_loaded", "policy_checked", "review_required", "completed"]
    assert all(event["claim_id"] == "CLM-1004" and "timestamp" in event for event in events)
    # Confirm the stream interface yields the same safe event sequence.
    assert list(reliability.stream_assessment_progress("CLM-1004", "run-1", ["claim_loaded", "completed"]))[-1]["event"] == "completed"
    # Reject an event label that could expose internal reasoning.
    with pytest.raises(ValueError):
        reliability.progress_event("chain_of_thought", "CLM-1004", "run-1", "hidden")
    # A failed run must never emit a later false completion.
    with pytest.raises(ValueError):
        reliability.assessment_progress("CLM-1004", "run-1", ["failed", "completed"])


# Confirm same-key requests reuse one row, and changed payloads are rejected.
def test_review_request_idempotency(tmp_path, monkeypatch):
    # Use a temporary SQLite file so tests never write to project data.
    monkeypatch.setattr(reliability, "REVIEW_DB", tmp_path / "reviews.sqlite")
    # Submit the same review payload twice under one key.
    first = reliability.create_review_request("key-1", "CLM-1004", "needs_review", "Synthetic policy needs inspection", ["POL-001"])
    replay = reliability.create_review_request("key-1", "CLM-1004", "needs_review", "Synthetic policy needs inspection", ["POL-001"])
    # Confirm only one review ID was created and the replay is marked.
    assert first["review_id"] == replay["review_id"]
    assert first["reused"] is False
    assert replay["reused"] is True
    # Reusing a key for a different recommendation must fail loudly.
    with pytest.raises(ValueError):
        reliability.create_review_request("key-1", "CLM-1004", "approve", "Different request payload", [])


def test_identical_pending_review_is_reused_across_sessions(tmp_path, monkeypatch):
    monkeypatch.setattr(reliability, "REVIEW_DB", tmp_path / "reviews.sqlite")
    first = reliability.create_review_request(
        "session-one", "CLM-1004", "human_review",
        "Synthetic policy needs inspection", ["POL-001:Coverage"],
    )
    replay = reliability.create_review_request(
        "session-two", "CLM-1004", "human_review",
        "Synthetic policy needs inspection", ["POL-001:Coverage"],
    )

    assert replay["review_id"] == first["review_id"]
    assert replay["reused"] is True
    assert len(reliability.review_audit_for_claim("CLM-1004")["reviews"]) == 1


def test_completed_review_allows_a_new_request_for_same_claim(tmp_path, monkeypatch):
    monkeypatch.setattr(reliability, "REVIEW_DB", tmp_path / "reviews.sqlite")
    first = reliability.create_review_request(
        "session-one", "CLM-1004", "human_review",
        "Synthetic policy needs inspection", ["POL-001:Coverage"],
    )
    reliability.record_review_decision(
        first["review_id"], "approve", "reviewer-1", "Approved for progression."
    )
    second = reliability.create_review_request(
        "session-two", "CLM-1004", "human_review",
        "Synthetic policy needs inspection", ["POL-001:Coverage"],
    )

    assert second["review_id"] != first["review_id"]
    assert second["reused"] is False


# Confirm Gemini fallback preserves citations and is explicitly unsuccessful.
def test_citation_fallback_is_clear():
    # Preserve a source citation when text generation is unavailable.
    citation = {"source": "POL-001", "section": "Coverage"}
    result = reliability.citation_fallback([citation], TimeoutError())
    # Ensure the response does not claim generation succeeded.
    assert result["generation_available"] is False
    assert result["citations"] == [citation]
