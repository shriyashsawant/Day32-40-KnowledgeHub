from typing import Any, TypedDict

from langgraph.types import interrupt

from knowledge_hub.claims.assessment_agents import policy_advisory
from knowledge_hub.claims.claims_service import get_claim_details
from knowledge_hub.claims.progress import assessment_progress
from knowledge_hub.data.reviews import (
    create_review_request,
    record_review_decision,
    review_audit,
)


class AssessmentState(TypedDict, total=False):
    """Carry the claim, specialist results, report and review through the graph."""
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


def apply_review_guidance(report: dict) -> None:
    """Combine the evidence checklist, coverage rules and optional wording check."""
    advisory = report.get("policy_assessment") or {}
    match = advisory.get("match") if advisory.get("status") == "completed" else None
    wording_action = ""
    if match == "conflict":
        wording_action = "Compare the incident with the cited policy pages. Resolve the possible conflict before progressing."
    elif match == "unclear":
        wording_action = "Check the full policy wording. Clarify any unresolved facts before progressing."

    missing = report.get("missing_information") or []
    required = [item.replace("_", " ") for item in missing if item != "police_report_if_required"]
    rules = report.get("policy_rule_ids") or []
    if report.get("recommendation") == "request_more_information" and required:
        action = "Request more information before progressing. Ask for " + ", ".join(required) + "."
    elif report.get("issues") or report.get("coverage_result") == "unavailable":
        action = "Verify the incomplete checks manually before allowing the claim to proceed."
    elif report.get("coverage_result") == "not_covered":
        action = "Review the apparent exclusion against the policy before deciding whether to proceed."
        if "PERIOD-001" in rules:
            action = "Check the current policy schedule against the incident date before progressing."
        elif "CANCEL-001" in rules:
            action = "Verify the cancellation effective date and escalate the coverage discrepancy."
    elif wording_action:
        action = wording_action
        report["recommendation"] = "review_policy_conflict" if match == "conflict" else "verify_policy_wording"
    elif "OD-ACC-001" in rules:
        action = "Review the damage photos and check policy exclusions. If the evidence supports the claim, approve progression to inspection."
    elif "THEFT-001" in rules or "FIRE-001" in rules:
        action = "Verify the cause of loss and the supporting authority report before progressing."
    else:
        action = "Check the incident against the cited wording and evidence before deciding."
    if wording_action and action != wording_action:
        action += " " + wording_action
    if "police_report_if_required" in missing:
        action += " Confirm whether a police report is required before requesting one."
    report["suggested_action"] = action


def report_agent(state: AssessmentState) -> dict[str, Any]:
    """Build the structured report in Python and request human review."""
    claim = state["claim"]
    policy = state["policy_result"]
    citations = state["evidence"].get("citations", [])
    issues = state["issues"]
    checks = {"policy": policy, "evidence": state["evidence"], "estimate": state["estimate"]}
    missing = missing_information(claim, checks, issues)

    if issues:
        recommendation = "request_more_information" if missing else "human_review"
    else:
        recommendation = route_claim(claim, policy)

    report = {
        "claim_id": state["claim_id"],
        "summary": claim.get("reported_description") or "No description supplied.",
        "coverage_result": policy.get("coverage_result", "unavailable"),
        "policy_rule_ids": policy.get("rule_ids", []),
        "coverage_reason": policy.get("reason"),
        "policy_assessment": policy_advisory(claim) if policy.get("ok") else None,
        "citations": citations,
        "evidence_present": claim.get("evidence_present", []),
        "missing_information": missing,
        "issues": issues,
        "attempts": {name: result["attempts"] for name, result in checks.items()},
        "estimate": state["estimate"],
        "recommendation": recommendation,
        "status": "incomplete" if issues else "preliminary_only",
    }
    review = state.get("review_request")
    if review:
        report["summary"] = review["request"]["rationale"]
        report["recommendation"] = review["request"]["recommendation"]
    apply_review_guidance(report)
    if not review:
        key = f"assessment-{state['claim_id']}-{state['execution_id']}"
        review = create_review_request(
            key,
            state["claim_id"],
            report["recommendation"],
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
