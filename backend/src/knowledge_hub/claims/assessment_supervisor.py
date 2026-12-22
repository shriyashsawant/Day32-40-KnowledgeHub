import logging

from langgraph.graph import END

from knowledge_hub.claims.assessment_limits import run_with_deadline
from knowledge_hub.claims.assessment_nodes import AssessmentState

CHECKS = {
    "policy_agent": ("policy_result", ("policy_number", "incident_date", "damage_type")),
    "evidence_agent": ("evidence", ("damage_type",)),
    "estimate_agent": ("estimate", ("damage_type", "vehicle_type", "severity")),
}


def is_transient_error(error: Exception) -> bool:
    """Retry specialist calls on timeouts, connection failures, rate limits and server errors."""
    status = getattr(error, "status_code", None)
    return (
        isinstance(error, (ConnectionError, TimeoutError))
        or status == 429
        or (isinstance(status, int) and 500 <= status <= 599)
    )


def validate_specialist_result(name, result):
    """A successful check needs its actual output before the report can use it."""
    if not isinstance(result, dict) or not isinstance(result.get("ok"), bool):
        raise ValueError("Invalid specialist result")
    if not result["ok"]:
        return
    if name == "estimate_agent" and not isinstance(result.get("total"), (int, float)):
        raise ValueError("Missing repair total")
    if name == "policy_agent" and not result.get("coverage_result"):
        raise ValueError("Missing coverage result")
    if name == "evidence_agent" and not result.get("citations"):
        raise ValueError("Missing citations")


def run_specialist(state: AssessmentState, *, name, agent, timeout):
    """Run one attempt. Each parallel branch writes to a different state field."""
    field, required = CHECKS[name]
    claim = state["claim"]
    missing = [key for key in required if not isinstance(claim.get(key), str) or not claim[key].strip()]
    if missing:
        failure = {
            "ok": False,
            "attempts": 0,
            "missing": missing,
            "message": "Missing input: " + ", ".join(missing),
        }
        return {field: failure}

    attempts = state.get(field, {}).get("attempts", 0) + 1
    try:
        result = run_with_deadline(agent, state, timeout)
        validate_specialist_result(name, result)
    except Exception as error:
        transient = is_transient_error(error)
        logging.getLogger(__name__).warning("%s attempt %s: %s", name, attempts, type(error).__name__)
        result = {
            "ok": False,
            "transient": transient,
            "message": "Check timed out." if isinstance(error, TimeoutError) else "Check unavailable.",
        }
    return {field: {**result, "attempts": attempts}}


def after_load(state: AssessmentState):
    """A missing record stops here. Otherwise start all three branches together."""
    return list(CHECKS) if state.get("claim") else END


def validate_results(state: AssessmentState):
    """Collect failures in a stable order after each parallel graph step."""
    issues = {}
    description = state["claim"].get("reported_description")
    if not isinstance(description, str) or not description.strip():
        issues["claim"] = "Missing incident description."
    for name, (field, _) in CHECKS.items():
        result = state[field]
        if not result["ok"]:
            issues[name] = result.get("message", "Check unavailable.")
    return {"issues": issues}


def next_step(state: AssessmentState, *, max_retries):
    """Retry only temporary failures. Successful branches keep their results."""
    retry = []
    for name, (field, _) in CHECKS.items():
        result = state[field]
        if not result["ok"] and result.get("transient") and result["attempts"] <= max_retries:
            retry.append(name)
    if retry:
        return retry
    return "prepare_report"
