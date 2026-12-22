from datetime import datetime, timezone

EVENT_MESSAGES = {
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


def progress_event(event_type: str, claim_id: str, execution_id: str, message: str) -> dict[str, str]:
    """Create a timestamped assessment update using an approved event name."""
    if event_type not in EVENT_MESSAGES:
        raise ValueError(f"unsupported progress event: {event_type}")
    if len(message) > 160:
        raise ValueError("progress message must be 160 characters or fewer")
    return {
        "event": event_type,
        "claim_id": claim_id,
        "execution_id": execution_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "message": message,
    }


def assessment_progress(claim_id: str, execution_id: str, stages: list[str]) -> list[dict[str, str]]:
    """Build ordered status updates with at most one terminal event."""
    if any(stage not in EVENT_MESSAGES for stage in stages):
        raise ValueError("stages contains an unsupported event")
    terminal = [stage for stage in stages if stage in {"completed", "failed"}]
    if len(terminal) > 1 or terminal and stages[-1] != terminal[0]:
        raise ValueError("completed and failed are terminal events and cannot be mixed")
    return [progress_event(stage, claim_id, execution_id, EVENT_MESSAGES[stage]) for stage in stages]
