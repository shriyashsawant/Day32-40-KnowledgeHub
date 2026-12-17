"""Plain Python helpers for bounded retries, safe events, and idempotent reviews."""

# Import asynchronous timing helpers for explicit timeouts and bounded backoff.
import asyncio
# Import JSON serialization for the tiny local review ledger.
import json
# Import SQLite because the review sample should survive process restarts.
import sqlite3
# Create stable UTC timestamps for progress events and review records.
from datetime import datetime, timezone
# Import paths for a project-local SQLite file.
from pathlib import Path
# Import callables and result types for generic retry helpers.
from typing import Any, Awaitable, Callable
# Reuse the project root without embedding an absolute user path.
from knowledge_hub.config.settings import PROJECT_ROOT

# Keep the small demo review ledger inside data and out of source code.
REVIEW_DB = PROJECT_ROOT / "data" / "knowledgehub_reviews.sqlite"
# Use only the progress labels approved for user-visible updates.
SAFE_EVENTS = ("claim_loaded", "policy_checked", "evidence_retrieved", "estimate_calculated", "specialists_completed", "review_required", "completed", "failed")


# Mark service failures that may be retried without retrying business outcomes.
class TransientServiceError(Exception):
    """A temporary upstream failure such as rate limiting or service outage."""


# Decide whether a raised error looks transient and may be retried.
def is_transient_error(error: Exception) -> bool:
    # Timeouts are safe to retry because they do not imply a business result.
    if isinstance(error, (TimeoutError, asyncio.TimeoutError, TransientServiceError)):
        return True
    # Retry only explicit HTTP rate-limit and server-error status codes.
    status = getattr(error, "status_code", None)
    return status == 429 or isinstance(status, int) and 500 <= status <= 599


# Run an async operation with a timeout and at most two transient retries.
async def run_with_retry(operation: Callable[[], Awaitable[Any]], timeout_seconds: float = 10.0, max_retries: int = 2, base_delay: float = 0.1, sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep) -> Any:
    # Reject unsafe policy values instead of silently allowing unlimited work.
    if timeout_seconds <= 0 or not 0 <= max_retries <= 2 or base_delay < 0:
        raise ValueError("timeout must be positive, retries 0–2, and delay non-negative")
    # Track retry attempts independently of business call results.
    attempt = 0
    while True:
        try:
            # Bound each network or database operation by an explicit timeout.
            return await asyncio.wait_for(operation(), timeout=timeout_seconds)
        except Exception as error:
            # Return validation, not-found, permission, and deterministic errors immediately.
            if not is_transient_error(error) or attempt >= max_retries:
                raise
            # Use exponential backoff capped at one second for a short demo.
            await sleep(min(base_delay * (2 ** attempt), 1.0))
            # Count only retries, so max_retries means retries after the first try.
            attempt += 1


# Execute a sync or async call with a deadline, without claiming a retry occurred.
async def run_with_timeout(operation: Callable[[], Awaitable[Any]], timeout_seconds: float = 10.0) -> Any:
    # Reject zero and negative timeouts before invoking the operation.
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    # Use asyncio's timeout primitive to cancel a slow async operation.
    return await asyncio.wait_for(operation(), timeout=timeout_seconds)


# Build one event that is safe to display to an officer.
def progress_event(event_type: str, claim_id: str, execution_id: str, message: str) -> dict[str, str]:
    # Reject unknown event labels to keep the stream predictable.
    if event_type not in SAFE_EVENTS:
        raise ValueError(f"unsupported progress event: {event_type}")
    # Require a short message, not model reasoning or internal prompt text.
    if len(message) > 160:
        raise ValueError("progress message must be 160 characters or fewer")
    # Return only identifiers, time, event name and safe short status text.
    return {"event": event_type, "claim_id": claim_id, "execution_id": execution_id, "timestamp": datetime.now(timezone.utc).isoformat(), "message": message}


# Emit a simple ordered stream for an already structured assessment result.
def assessment_progress(claim_id: str, execution_id: str, stages: list[str]) -> list[dict[str, str]]:
    # Allow only event names defined by the safe stream contract.
    if any(stage not in SAFE_EVENTS for stage in stages):
        raise ValueError("stages contains an unsupported event")
    # Require one terminal status at most, and keep it as the final event.
    terminal = [stage for stage in stages if stage in {"completed", "failed"}]
    if len(terminal) > 1 or terminal and stages[-1] != terminal[0]:
        raise ValueError("completed and failed are terminal events and cannot be mixed")
    # Prepare plain safe descriptions with no model-generated reasoning.
    descriptions = {"claim_loaded": "Claim details loaded.", "policy_checked": "Policy rules checked.", "evidence_retrieved": "Evidence search finished.", "estimate_calculated": "Estimate calculation finished.", "specialists_completed": "Specialist checks finished.", "review_required": "Human review is required.", "completed": "Assessment finished.", "failed": "Assessment stopped with an error."}
    # Preserve the caller's real event order and create an execution trace.
    return [progress_event(stage, claim_id, execution_id, descriptions[stage]) for stage in stages]


# Yield one safe progress record at a time for a streaming caller.
def stream_assessment_progress(claim_id: str, execution_id: str, stages: list[str]):
    # Reuse the same validator and event builder as the list-based example.
    for event in assessment_progress(claim_id, execution_id, stages):
        # Yield each record individually for server-sent events or a UI stream.
        yield event


# Create one review record, returning the existing one for a repeated key.
def create_review_request(idempotency_key: str, claim_id: str, recommendation: str, rationale: str, evidence: list[str]) -> dict[str, Any]:
    # Reject missing keys and claim IDs so repeat behavior is always addressable.
    if not idempotency_key.strip() or not claim_id.strip():
        raise ValueError("idempotency_key and claim_id are required")
    # Ensure the local data folder exists before opening the SQLite database.
    Path(REVIEW_DB).parent.mkdir(parents=True, exist_ok=True)
    # Store the request fields as stable JSON for exact replay comparison.
    payload = {"claim_id": claim_id, "recommendation": recommendation, "rationale": rationale, "evidence": evidence}
    # Connect with a short timeout and create the unique-key table if needed.
    with sqlite3.connect(REVIEW_DB, timeout=5) as connection:
        # Serialize request creation so two UI sessions cannot both create an
        # outstanding review for the same claim at the same time.
        connection.execute("BEGIN IMMEDIATE")
        # Make the idempotency key unique at the database level.
        connection.execute("CREATE TABLE IF NOT EXISTS review_requests (id INTEGER PRIMARY KEY, idempotency_key TEXT UNIQUE, payload TEXT NOT NULL, created_at TEXT NOT NULL)")
        # Decisions are created here so pending requests can be identified
        # even when no reviewer has acted yet.
        connection.execute("CREATE TABLE IF NOT EXISTS review_decisions (id INTEGER PRIMARY KEY, review_id INTEGER NOT NULL, decision TEXT NOT NULL, reviewer_id TEXT NOT NULL, reason TEXT NOT NULL, previous_status TEXT NOT NULL, new_status TEXT NOT NULL, created_at TEXT NOT NULL, new_recommendation TEXT, missing_items TEXT NOT NULL DEFAULT '[]')")
        # Return the prior record instead of making a duplicate request.
        existing = connection.execute("SELECT id, payload, created_at FROM review_requests WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
        if existing:
            # Reject accidental reuse of a key for different request contents.
            if existing[1] != json.dumps(payload, sort_keys=True):
                raise ValueError("idempotency key was already used for a different request")
            # Mark the replay explicitly for callers and tests.
            return {"review_id": existing[0], "idempotency_key": idempotency_key, "created_at": existing[2], "request": payload, "reused": True}
        # Reuse an identical still-pending request even if it was prepared
        # from another Streamlit/API session with a different execution key.
        pending = connection.execute(
            """
            SELECT r.id, r.idempotency_key, r.payload, r.created_at
            FROM review_requests AS r
            WHERE json_extract(r.payload, '$.claim_id') = ?
              AND NOT EXISTS (
                  SELECT 1 FROM review_decisions AS d WHERE d.review_id = r.id
              )
            ORDER BY r.id DESC
            LIMIT 1
            """,
            (claim_id,),
        ).fetchone()
        if pending:
            if pending[2] != json.dumps(payload, sort_keys=True):
                raise ValueError(
                    f"claim {claim_id} already has a pending review request with different assessment details"
                )
            return {
                "review_id": pending[0],
                "idempotency_key": pending[1],
                "created_at": pending[3],
                "request": payload,
                "reused": True,
            }
        # Add one new review row and commit it before returning success.
        created_at = datetime.now(timezone.utc).isoformat()
        cursor = connection.execute("INSERT INTO review_requests (idempotency_key, payload, created_at) VALUES (?, ?, ?)", (idempotency_key, json.dumps(payload, sort_keys=True), created_at))
        # Return a compact record with a stable integer identifier.
        return {"review_id": cursor.lastrowid, "idempotency_key": idempotency_key, "created_at": created_at, "request": payload, "reused": False}


# Record an auditable reviewer action while preserving the original recommendation.
def record_review_decision(review_id: int, decision: str, reviewer_id: str, reason: str, new_recommendation: str | None = None, missing_items: list[str] | None = None) -> dict[str, Any]:
    # Accept only the three documented decision values.
    if decision not in {"approve", "override", "request_more_information"}:
        raise ValueError("decision must be approve, override, or request_more_information")
    # Require an identified reviewer and a useful written reason.
    if not reviewer_id.strip() or len(reason.strip()) < 10:
        raise ValueError("reviewer_id is required and reason must contain at least 10 characters")
    # Require an explicit revised recommendation when the reviewer overrides.
    if decision == "override" and not (new_recommendation and new_recommendation.strip()):
        raise ValueError("override requires new_recommendation")
    # Require specific missing items when the reviewer requests more information.
    if decision == "request_more_information" and not missing_items:
        raise ValueError("request_more_information requires missing_items")
    # Map choices to clear workflow statuses without settling a claim.
    next_status = {"approve": "approved_for_progression", "override": "overridden_for_progression", "request_more_information": "more_information_requested"}[decision]
    # Open the same local decision ledger with a bounded database wait.
    with sqlite3.connect(REVIEW_DB, timeout=5) as connection:
        # Make the reviewer decision list append-only for audit display.
        connection.execute("CREATE TABLE IF NOT EXISTS review_decisions (id INTEGER PRIMARY KEY, review_id INTEGER NOT NULL, decision TEXT NOT NULL, reviewer_id TEXT NOT NULL, reason TEXT NOT NULL, previous_status TEXT NOT NULL, new_status TEXT NOT NULL, created_at TEXT NOT NULL, new_recommendation TEXT, missing_items TEXT NOT NULL DEFAULT '[]')")
        # Add decision fields when opening a database created by an older schema.
        columns = {row[1] for row in connection.execute("PRAGMA table_info(review_decisions)").fetchall()}
        if "new_recommendation" not in columns:
            connection.execute("ALTER TABLE review_decisions ADD COLUMN new_recommendation TEXT")
        if "missing_items" not in columns:
            connection.execute("ALTER TABLE review_decisions ADD COLUMN missing_items TEXT NOT NULL DEFAULT '[]'")
        # Load the original recommendation so it remains separate from the decision.
        original = connection.execute("SELECT payload FROM review_requests WHERE id = ?", (review_id,)).fetchone()
        if original is None:
            raise ValueError(f"review request {review_id} was not found")
        # Read the latest status, or use the original pending state on first review.
        last = connection.execute("SELECT new_status FROM review_decisions WHERE review_id = ? ORDER BY id DESC LIMIT 1", (review_id,)).fetchone()
        previous_status = last[0] if last else "awaiting_review"
        # Timestamp the decision in UTC for a portable audit record.
        created_at = datetime.now(timezone.utc).isoformat()
        # Append the decision as a new row without changing the original request.
        cursor = connection.execute("INSERT INTO review_decisions (review_id, decision, reviewer_id, reason, previous_status, new_status, created_at, new_recommendation, missing_items) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (review_id, decision, reviewer_id, reason, previous_status, next_status, created_at, new_recommendation, json.dumps(missing_items or [])))
        # Return both original recommendation and the separate reviewer action.
        return {"decision_id": cursor.lastrowid, "review_id": review_id, "original_request": json.loads(original[0]), "decision": decision, "reviewer_id": reviewer_id, "reason": reason, "new_recommendation": new_recommendation, "missing_items": missing_items or [], "previous_status": previous_status, "new_status": next_status, "created_at": created_at}


# Read the original review request and all recorded decisions for one case.
def review_audit(review_id: int) -> dict[str, Any]:
    # Open the local database with a bounded wait.
    with sqlite3.connect(REVIEW_DB, timeout=5) as connection:
        # Return the original request by stable review identifier.
        original = connection.execute("SELECT idempotency_key, payload, created_at FROM review_requests WHERE id = ?", (review_id,)).fetchone()
        if original is None:
            return {"ok": False, "error_code": "REVIEW_NOT_FOUND"}
        # Read decisions in the order they were appended.
        connection.execute("CREATE TABLE IF NOT EXISTS review_decisions (id INTEGER PRIMARY KEY, review_id INTEGER NOT NULL, decision TEXT NOT NULL, reviewer_id TEXT NOT NULL, reason TEXT NOT NULL, previous_status TEXT NOT NULL, new_status TEXT NOT NULL, created_at TEXT NOT NULL, new_recommendation TEXT, missing_items TEXT NOT NULL DEFAULT '[]')")
        columns = {row[1] for row in connection.execute("PRAGMA table_info(review_decisions)").fetchall()}
        if "new_recommendation" not in columns:
            connection.execute("ALTER TABLE review_decisions ADD COLUMN new_recommendation TEXT")
        if "missing_items" not in columns:
            connection.execute("ALTER TABLE review_decisions ADD COLUMN missing_items TEXT NOT NULL DEFAULT '[]'")
        decisions = connection.execute("SELECT decision, reviewer_id, reason, previous_status, new_status, created_at, new_recommendation, missing_items FROM review_decisions WHERE review_id = ? ORDER BY id", (review_id,)).fetchall()
        # Return an explicit timeline alongside the preserved original request.
        return {"ok": True, "review_id": review_id, "idempotency_key": original[0], "request": json.loads(original[1]), "created_at": original[2], "decisions": [{"decision": row[0], "reviewer_id": row[1], "reason": row[2], "previous_status": row[3], "new_status": row[4], "created_at": row[5], "new_recommendation": row[6], "missing_items": json.loads(row[7])} for row in decisions]}


# Read every review record associated with a synthetic claim ID.
def review_audit_for_claim(claim_id: str) -> dict[str, Any]:
    # Open the same local database with a bounded wait.
    with sqlite3.connect(REVIEW_DB, timeout=5) as connection:
        # Read requests in insertion order and inspect their JSON claim IDs.
        requests = connection.execute("SELECT id, payload FROM review_requests ORDER BY id").fetchall()
    # Keep only records whose stored claim ID matches the requested case.
    matching_ids = [review_id for review_id, payload in requests if json.loads(payload).get("claim_id") == claim_id]
    # Return one compact case timeline for each review request.
    return {"ok": True, "claim_id": claim_id, "reviews": [review_audit(review_id) for review_id in matching_ids]}


# Return cited source snippets when a generation service is unavailable.
def citation_fallback(citations: list[dict[str, Any]], error: Exception | None = None) -> dict[str, Any]:
    # Keep the message explicit and never imply that text generation succeeded.
    answer = "Answer generation is unavailable. Review the retrieved evidence below."
    # Return the provided citations unchanged so provenance remains inspectable.
    return {"answer": answer, "citations": citations, "generation_available": False, "error_code": "GENERATION_UNAVAILABLE"}
