"""State and individual steps for the claims assessment workflow."""

from typing import Any, TypedDict

from langgraph.types import interrupt

from knowledge_hub.claims.claims_service import get_claim_details
from knowledge_hub.claims.progress import assessment_progress
from knowledge_hub.data.reviews import (
    create_review_request,
    record_review_decision,
    review_audit,
)


class AssessmentState(TypedDict, total=False):
    claim_id: str
    execution_id: str
    error: dict[str, Any]
    claim: dict[str, Any]
    policy_result: dict[str, Any]
    evidence: dict[str, Any]
    issues: dict[str, str]
    estimate: dict[str, Any]
    report: dict[str, Any]
    review_request: dict[str, Any]
    reviewer_input: dict[str, Any]
    reviewer_decision: dict[str, Any]
    audit: dict[str, Any]
    status: str
    events: list[dict[str, str]]


def load_claim_node(state: AssessmentState) -> dict[str, Any]:
    """Load the claim once so all three checks read the same information."""
    result = get_claim_details(state["claim_id"])
    if not result.get("ok"):
        return {
            "status": "failed",
            "error": result,
            "events": assessment_progress(state["claim_id"], state["execution_id"], ["failed"]),
        }
    return {
        "claim": result["claim"],
        "status": "claim_loaded",
        "events": assessment_progress(state["claim_id"], state["execution_id"], ["claim_loaded"]),
    }


def route_claim(claim: dict[str, Any], policy_result: dict[str, Any]) -> str:
    """Recommend a follow-up only when uncertain coverage needs specific evidence."""
    if not claim:
        return "failed"

    coverage = policy_result.get("coverage_result")
    if policy_result.get("ok") and coverage not in {"not_covered", "needs_review"}:
        return "human_review"

    required = ("close_up", "police_report", "keys_information",
                "fire_authority_report", "inspection_findings")
    for item in claim.get("evidence_missing") or []:
        if item == "police_report_if_required":
            continue
        if item.startswith(required):
            return "request_more_information"
    return "human_review"


def missing_information(claim, checks, issues):
    """Combine the customer's checklist with fields the specialists could not find."""
    missing = list(claim.get("evidence_missing") or [])
    if "claim" in issues:
        missing.append("reported_description")
    for result in checks.values():
        for field in result.get("missing", []):
            if field not in missing:
                missing.append(field)
    return missing


def report_agent(state: AssessmentState) -> dict[str, Any]:
    """Build the structured report in Python and request human review."""
    claim = state["claim"]
    policy = state["policy_result"]
    citations = state["evidence"].get("citations", [])
    issues = state["issues"]
    checks = {"policy": policy, "evidence": state["evidence"], "estimate": state["estimate"]}
    missing = missing_information(claim, checks, issues)

    # A service outage alone should never prompt the customer for more documents.
    if issues:
        recommendation = "request_more_information" if missing else "human_review"
    else:
        recommendation = route_claim(claim, policy)

    report = {
        "claim_id": state["claim_id"],
        "summary": claim.get("reported_description") or "No description supplied.",
        "coverage_result": policy.get("coverage_result", "unavailable"),
        "policy_rule_ids": policy.get("rule_ids", []),
        "policy_assessment": policy.get("policy_assessment"),
        "citations": citations,
        "evidence_present": claim.get("evidence_present", []),
        "missing_information": missing,
        "issues": issues,
        "attempts": {name: result["attempts"] for name, result in checks.items()},
        "estimate": state["estimate"],
        "recommendation": recommendation,
        "status": "incomplete" if issues else "preliminary_only",
    }
    # Reopening a pending review must preserve the original recommendation.
    review = state.get("review_request")
    if review:
        report["summary"] = review["request"]["rationale"]
        report["recommendation"] = review["request"]["recommendation"]
    else:
        key = f"assessment-{state['claim_id']}-{state['execution_id']}"
        review = create_review_request(
            key,
            state["claim_id"],
            recommendation,
            report["summary"],
            [f"{item['document_id']}:{item['section']}" for item in citations],
            report=report,
        )
    stages = []
    for name, stage in [("policy", "policy_checked"), ("evidence", "evidence_retrieved"),
                        ("estimate", "estimate_calculated")]:
        if checks[name]["ok"]:
            stages.append(stage)
    stages.extend(["assessment_incomplete" if issues else "specialists_completed", "review_required"])
    events = state["events"] + assessment_progress(state["claim_id"], state["execution_id"], stages)
    return {"report": report, "review_request": review, "status": "awaiting_review", "events": events}


def await_human_review_node(state: AssessmentState) -> dict[str, Any]:
    """Pause this graph until a reviewer submits a decision through the API."""
    reviewer_input = interrupt(
        {
            "review_id": state["review_request"]["review_id"],
            "report": state["report"],
            "accepted_decisions": ["approve", "override", "request_more_information"],
        }
    )
    return {"reviewer_input": reviewer_input}


def apply_human_decision_node(state: AssessmentState) -> dict[str, Any]:
    """Save the decision separately so the preliminary report remains available."""
    decision = state["reviewer_input"]
    recorded = record_review_decision(
        state["review_request"]["review_id"],
        decision["decision"],
        decision["reviewer_id"],
        decision["reason"],
        decision.get("new_recommendation"),
        decision.get("missing_items"),
    )
    audit = review_audit(state["review_request"]["review_id"])
    events = list(state.get("events", [])) + assessment_progress(
        state["claim_id"], state["execution_id"], ["completed"]
    )
    return {
        "reviewer_decision": recorded,
        "audit": audit,
        "status": recorded["new_status"],
        "events": events,
    }
