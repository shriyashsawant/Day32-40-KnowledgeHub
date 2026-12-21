"""User-visible assessment events."""

from datetime import datetime, timezone

SAFE_EVENTS = (
    "claim_loaded",
    "policy_checked",
    "evidence_retrieved",
    "estimate_calculated",
    "assessment_incomplete",
    "specialists_completed",
    "review_required",
    "completed",
    "failed",
)


def progress_event(event_type: str, claim_id: str, execution_id: str, message: str) -> dict[str, str]:
    # Reject unknown event labels to keep the stream predictable.
    if event_type not in SAFE_EVENTS:
        raise ValueError(f"unsupported progress event: {event_type}")
    # Require a short message, not model reasoning or internal prompt text.
    if len(message) > 160:
        raise ValueError("progress message must be 160 characters or fewer")
    # Return only identifiers, time, event name and safe short status text.
    return {
        "event": event_type,
        "claim_id": claim_id,
        "execution_id": execution_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "message": message,
    }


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
    descriptions = {
        "claim_loaded": "Claim details loaded.",
        "policy_checked": "Policy rules checked.",
        "evidence_retrieved": "Evidence search finished.",
        "estimate_calculated": "Estimate calculation finished.",
        "assessment_incomplete": "Some checks are unavailable. Review the report warnings.",
        "specialists_completed": "Specialist checks finished.",
        "review_required": "Human review is required.",
        "completed": "Assessment finished.",
        "failed": "Assessment stopped with an error.",
    }
    # Preserve the caller's real event order and create an execution trace.
    return [progress_event(stage, claim_id, execution_id, descriptions[stage]) for stage in stages]


# Yield one safe progress record at a time for a streaming caller.
def stream_assessment_progress(claim_id: str, execution_id: str, stages: list[str]):
    # Reuse the same validator and event builder as the list-based example.
    for event in assessment_progress(claim_id, execution_id, stages):
        # Yield each record individually for server-sent events or a UI stream.
        yield event
