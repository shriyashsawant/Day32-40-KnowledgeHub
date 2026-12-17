"""End-to-end synthetic claims assessment with a human-review pause.

Multi-node LangGraph with a checkpointer: load -> coverage -> evidence ->
estimate -> report -> pause for reviewer -> apply decision.
"""

from typing import Any, TypedDict

from langgraph.types import Command, interrupt
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from knowledge_hub.data.claims_data import load_json
from knowledge_hub.claims.claims_service import (
    get_claim_details,
    lookup_policy_coverage,
    search_claim_documents,
    search_synthetic_pack,
)
from knowledge_hub.retrieve.reliability import (
    assessment_progress,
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
    evidence: list[dict[str, Any]]
    estimate: dict[str, Any]
    report: dict[str, Any]
    review_request: dict[str, Any]
    reviewer_input: dict[str, Any]
    reviewer_decision: dict[str, Any]
    audit: dict[str, Any]
    status: str
    events: list[dict[str, str]]


def load_claim_node(state: AssessmentState) -> dict[str, Any]:
    result = get_claim_details(state["claim_id"])
    if not result.get("ok"):
        return {"status": "failed", "error": result,
                "events": assessment_progress(state["claim_id"], state["execution_id"], ["failed"])}
    return {"claim": result["claim"], "status": "claim_loaded",
            "events": assessment_progress(state["claim_id"], state["execution_id"], ["claim_loaded"])}


def after_claim(state: AssessmentState) -> str:
    return "continue" if state.get("claim") else "stop"


def check_policy_node(state: AssessmentState) -> dict[str, Any]:
    claim = state["claim"]
    result = lookup_policy_coverage(claim["policy_number"], claim["incident_date"], claim["damage_type"])
    events = list(state.get("events", [])) + assessment_progress(state["claim_id"], state["execution_id"], ["policy_checked"])
    return {"policy_result": result, "status": "policy_checked", "events": events}


def retrieve_evidence_node(state: AssessmentState) -> dict[str, Any]:
    query = f"{state['claim']['damage_type']} accident evidence claim inspection"
    try:
        evidence = search_claim_documents(query, "claims_officer", 5)
    except RuntimeError as error:
        if "index is empty" not in str(error):
            raise
        evidence = search_synthetic_pack(query, ["policy", "sop"], 5, "claims_officer")
    events = list(state.get("events", [])) + assessment_progress(state["claim_id"], state["execution_id"], ["evidence_retrieved"])
    return {"evidence": evidence, "status": "evidence_retrieved", "events": events}


def calculate_estimate(damage_type: str, vehicle_type: str, severity: str) -> dict[str, Any]:
    rate_card = load_json("structured_data/rate_card.json")
    if (
        damage_type not in rate_card["damage_types"]
        or vehicle_type not in rate_card["labour_rate_per_hour"]
        or severity not in rate_card["severity_multiplier"]
    ):
        return {
            "ok": False,
            "error_code": "VALIDATION_ERROR",
            "message": "damage_type, vehicle_type, or severity is not in the sample rate card",
        }

    damage = rate_card["damage_types"][damage_type]
    multiplier = rate_card["severity_multiplier"][severity]
    hourly_rate = rate_card["labour_rate_per_hour"][vehicle_type]

    # Round each displayed charge before adding tax so the breakdown reconciles.
    line_items = [
        {"item": name, "amount": round(amount * multiplier, 2)}
        for name, amount in damage["parts"].items()
    ]
    parts = sum(item["amount"] for item in line_items)
    labour = round(damage["labour_hours"] * hourly_rate * multiplier, 2)
    subtotal = parts + labour
    tax = round(subtotal * rate_card["tax_rate"], 2)
    return {
        "ok": True,
        "rate_card_id": rate_card["rate_card_id"],
        "currency": rate_card["currency"],
        "line_items": line_items,
        "labour": labour,
        "tax": tax,
        "total": round(subtotal + tax, 2),
        "assumptions": [rate_card["calculation_note"], f"severity multiplier: {multiplier}"],
    }


def estimate_node(state: AssessmentState) -> dict[str, Any]:
    claim = state["claim"]
    result = calculate_estimate(claim["damage_type"], claim["vehicle_type"], claim.get("severity", "moderate"))
    events = list(state.get("events", [])) + assessment_progress(state["claim_id"], state["execution_id"], ["estimate_calculated"])
    return {"estimate": result, "status": "estimate_calculated", "events": events}


def route_claim(claim: dict[str, Any], policy_result: dict[str, Any]) -> str:
    if not claim:
        return "failed"
    if not policy_result.get("ok") or policy_result.get("coverage_result") in {"not_covered", "needs_review"}:
        missing = claim.get("evidence_missing", [])
        required_prefixes = ("close_up", "police_report", "keys_information", "fire_authority_report", "inspection_findings")
        if any(item.startswith(required_prefixes) and item != "police_report_if_required" for item in missing):
            return "request_more_information"
        return "human_review"
    return "human_review"


def specialist_report_node(state: AssessmentState) -> dict[str, Any]:
    recommendation = route_claim(state["claim"], state["policy_result"])
    citations = [{"document_id": item["document_id"], "section": item["section"]} for item in state.get("evidence", [])]
    claim = state["claim"]
    policy = state["policy_result"]
    report = {
        "claim_id": state["claim_id"],
        "summary": claim["reported_description"],
        "coverage_result": policy.get("coverage_result"),
        "policy_rule_ids": policy.get("rule_ids", []),
        "citations": citations,
        "evidence_present": claim.get("evidence_present", []),
        "missing_information": claim.get("evidence_missing", []),
        "estimate": state["estimate"],
        "recommendation": recommendation,
        "status": "preliminary_only",
    }
    key = f"assessment-{state['claim_id']}-{state['execution_id']}"
    review = create_review_request(key, state["claim_id"], recommendation, report["summary"], [f"{item['document_id']}:{item['section']}" for item in citations])
    events = list(state.get("events", [])) + assessment_progress(state["claim_id"], state["execution_id"], ["specialists_completed", "review_required"])
    return {"report": report, "review_request": review, "status": "awaiting_review", "events": events}


def await_human_review_node(state: AssessmentState) -> dict[str, Any]:
    reviewer_input = interrupt({"review_id": state["review_request"]["review_id"], "report": state["report"], "accepted_decisions": ["approve", "override", "request_more_information"]})
    return {"reviewer_input": reviewer_input}


def apply_human_decision_node(state: AssessmentState) -> dict[str, Any]:
    decision = state["reviewer_input"]
    recorded = record_review_decision(state["review_request"]["review_id"], decision["decision"], decision["reviewer_id"], decision["reason"], decision.get("new_recommendation"), decision.get("missing_items"))
    audit = review_audit(state["review_request"]["review_id"])
    events = list(state.get("events", [])) + assessment_progress(state["claim_id"], state["execution_id"], ["completed"])
    return {"reviewer_decision": recorded, "audit": audit, "status": recorded["new_status"], "events": events}


def build_assessment_graph(checkpointer=None):
    builder = StateGraph(AssessmentState)
    builder.add_node("load_claim", load_claim_node)
    builder.add_node("check_policy", check_policy_node)
    builder.add_node("retrieve_evidence", retrieve_evidence_node)
    builder.add_node("calculate_estimate", estimate_node)
    builder.add_node("prepare_report", specialist_report_node)
    builder.add_node("await_human_review", await_human_review_node)
    builder.add_node("apply_human_decision", apply_human_decision_node)
    builder.add_edge(START, "load_claim")
    builder.add_conditional_edges("load_claim", after_claim, {"continue": "check_policy", "stop": END})
    builder.add_edge("check_policy", "retrieve_evidence")
    builder.add_edge("retrieve_evidence", "calculate_estimate")
    builder.add_edge("calculate_estimate", "prepare_report")
    builder.add_edge("prepare_report", "await_human_review")
    builder.add_edge("await_human_review", "apply_human_decision")
    builder.add_edge("apply_human_decision", END)
    return builder.compile(checkpointer=checkpointer or MemorySaver())


def run_release_demo(claim_id: str, decision: dict[str, str], execution_id: str = "assessment-demo") -> dict[str, Any]:
    graph = build_assessment_graph()
    config = {"configurable": {"thread_id": execution_id}}
    paused = graph.invoke({"claim_id": claim_id, "execution_id": execution_id}, config)
    if not paused.get("__interrupt__"):
        return {"ok": False, "state": paused, "paused": False}
    resumed = graph.invoke(Command(resume=decision), config)
    return {"ok": True, "paused": True, "report": resumed["report"], "status": resumed["status"], "events": resumed["events"], "review_request": resumed["review_request"], "reviewer_decision": resumed["reviewer_decision"], "audit": resumed["audit"]}
