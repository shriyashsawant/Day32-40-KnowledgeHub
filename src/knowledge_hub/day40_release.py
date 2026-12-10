"""Small end-to-end synthetic claims assessment with a human-review pause."""

# Import shared deterministic services and citation-aware local corpus search.
from typing import Any, TypedDict
# Use LangGraph's interrupt and command to pause and resume one workflow thread.
from langgraph.types import Command, interrupt
# Use the in-memory checkpointer only for this one local demo execution.
from langgraph.checkpoint.memory import MemorySaver
# Build a small explicit graph with start and end nodes.
from langgraph.graph import END, START, StateGraph
# Reuse shared local JSON-backed claim services.
from knowledge_hub.claims_data import load_json
from knowledge_hub.claims_service import get_claim_details, lookup_policy_coverage, search_claim_documents, search_synthetic_pack
# Reuse the local, deterministic request and reviewer audit ledger.
from knowledge_hub.day39_reliability import assessment_progress, create_review_request, record_review_decision, review_audit


# Keep every workflow value visible in a simple typed state object.
class AssessmentState(TypedDict, total=False):
    # Store the requested synthetic claim identifier.
    claim_id: str
    # Give all progress and review actions one correlation identifier.
    execution_id: str
    # Hold authoritative claim facts returned from the local dataset.
    claim: dict[str, Any]
    # Hold deterministic policy coverage facts and rule references.
    policy_result: dict[str, Any]
    # Hold cited policy and procedure evidence snippets.
    evidence: list[dict[str, Any]]
    # Hold the deterministic indicative estimate.
    estimate: dict[str, Any]
    # Hold typed preliminary findings and recommendation.
    report: dict[str, Any]
    # Hold the persisted request key and integer review ID.
    review_request: dict[str, Any]
    # Hold reviewer fields returned when the graph resumes from its pause.
    reviewer_input: dict[str, Any]
    # Hold the persisted decision and its audit timeline.
    reviewer_decision: dict[str, Any]
    audit: dict[str, Any]
    # Hold a safe status and public progress-event list.
    status: str
    events: list[dict[str, str]]


# Load one claim, with a controlled early end for unknown IDs.
def load_claim_node(state: AssessmentState) -> dict[str, Any]:
    # Get the same structured claim row used by Days 36–39.
    result = get_claim_details(state["claim_id"])
    # Keep a safe failure status and no fabricated claim details.
    if not result.get("ok"):
        return {"status": "failed", "error": result, "events": assessment_progress(state["claim_id"], state["execution_id"], ["failed"])}
    # Store the authoritative local fixture and emit one safe progress event.
    return {"claim": result["claim"], "status": "claim_loaded", "events": assessment_progress(state["claim_id"], state["execution_id"], ["claim_loaded"])}


# Route only known claims through the rest of the review graph.
def after_claim(state: AssessmentState) -> str:
    # Stop at the graph boundary when the claim lookup failed.
    return "continue" if state.get("claim") else "stop"


# Apply the shared deterministic coverage rules to the claim's own fields.
def check_policy_node(state: AssessmentState) -> dict[str, Any]:
    # Read only structured claim fields, not model-generated values.
    claim = state["claim"]
    # Use the Day 38 shared service function for the policy decision.
    result = lookup_policy_coverage(claim["policy_number"], claim["incident_date"], claim["damage_type"])
    # Append a safe progress record after the rule check completes.
    events = list(state.get("events", [])) + assessment_progress(state["claim_id"], state["execution_id"], ["policy_checked"])
    # Return both result and visible status update.
    return {"policy_result": result, "status": "policy_checked", "events": events}


# Find policy and SOP passages from the included synthetic PDFs with citations.
def retrieve_evidence_node(state: AssessmentState) -> dict[str, Any]:
    # Search the policy and procedure groups for the reported damage and workflow.
    query = f"{state['claim']['damage_type']} accident evidence claim inspection"
    # Prefer the indexed, metadata-filtered Chroma corpus.
    try:
        evidence = search_claim_documents(query, "claims_officer", 5)
    # Keep offline tests usable when the ignored local index has not been built.
    except RuntimeError as error:
        if "index is empty" not in str(error):
            raise
        evidence = search_synthetic_pack(query, ["policy", "sop"], 5, "claims_officer")
    # Add one public event without streaming the retrieved text.
    events = list(state.get("events", [])) + assessment_progress(state["claim_id"], state["execution_id"], ["evidence_retrieved"])
    # Store cited evidence and the progress event.
    return {"evidence": evidence, "status": "evidence_retrieved", "events": events}


# Calculate a fixed, repeatable estimate from the synthetic rate-card JSON.
def calculate_estimate(damage_type: str, vehicle_type: str, severity: str) -> dict[str, Any]:
    # Read the small versioned sample rate card.
    rate_card = load_json("structured_data/rate_card.json")
    # Reject any values that are not present in the sample price list.
    if damage_type not in rate_card["damage_types"] or vehicle_type not in rate_card["labour_rate_per_hour"] or severity not in rate_card["severity_multiplier"]:
        return {"ok": False, "error_code": "VALIDATION_ERROR", "message": "damage_type, vehicle_type, or severity is not in the sample rate card"}
    # Read the selected part prices and multiply each by the severity band.
    damage = rate_card["damage_types"][damage_type]
    multiplier = rate_card["severity_multiplier"][severity]
    # Build deterministic part line items from the versioned sample values.
    line_items = [{"item": name, "amount": round(amount * multiplier, 2)} for name, amount in damage["parts"].items()]
    # Calculate labour with the selected vehicle-class rate.
    labour = round(damage["labour_hours"] * rate_card["labour_rate_per_hour"][vehicle_type] * multiplier, 2)
    # Add tax to the parts and labour subtotal when the sample rate card models tax.
    subtotal = sum(item["amount"] for item in line_items) + labour
    tax = round(subtotal * rate_card["tax_rate"], 2)
    # Return a deterministic teaching estimate and its assumptions.
    return {"ok": True, "rate_card_id": rate_card["rate_card_id"], "currency": rate_card["currency"], "line_items": line_items, "labour": labour, "tax": tax, "total": round(subtotal + tax, 2), "assumptions": [rate_card["calculation_note"], f"severity multiplier: {multiplier}"]}


# Attach the estimate and a safe event to the workflow state.
def estimate_node(state: AssessmentState) -> dict[str, Any]:
    # Use claim facts from the synthetic record for all calculator arguments.
    claim = state["claim"]
    result = calculate_estimate(claim["damage_type"], claim["vehicle_type"], claim.get("severity", "moderate"))
    # Add one safe progress event after the deterministic calculator returns.
    events = list(state.get("events", [])) + assessment_progress(state["claim_id"], state["execution_id"], ["estimate_calculated"])
    # Keep both the calculation and the explicit workflow status.
    return {"estimate": result, "status": "estimate_calculated", "events": events}


# Decide whether missing evidence needs a request for more information.
def route_claim(claim: dict[str, Any], policy_result: dict[str, Any]) -> str:
    # Route unknown claims to a controlled failure path.
    if not claim:
        return "failed"
    # Keep non-covered and ambiguous policies under human review.
    if not policy_result.get("ok") or policy_result.get("coverage_result") in {"not_covered", "needs_review"}:
        # Use the synthetic case scenario rules to identify mandatory gaps.
        missing = claim.get("evidence_missing", [])
        # Ignore conditional police reports unless the data marks them unconditionally missing.
        required_prefixes = ("close_up", "police_report", "keys_information", "fire_authority_report", "inspection_findings")
        # Request information only for explicit evidence requirements.
        if any(item.startswith(required_prefixes) and item != "police_report_if_required" for item in missing):
            return "request_more_information"
        # Ask a reviewer to assess coverage, expired terms, and conditional evidence.
        return "human_review"
    # Keep every recommendation behind a reviewer decision.
    return "human_review"


# Combine fixed tool outputs into a short preliminary report for a reviewer.
def specialist_report_node(state: AssessmentState) -> dict[str, Any]:
    # Run the explicit route rule over tool facts and evidence requirements.
    recommendation = route_claim(state["claim"], state["policy_result"])
    # Build one citation list from source IDs and page numbers.
    citations = [{"document_id": item["document_id"], "section": item["section"]} for item in state.get("evidence", [])]
    # Keep the output structured so a human can inspect each field.
    report = {"claim_id": state["claim_id"], "summary": state["claim"]["reported_description"], "coverage_result": state["policy_result"].get("coverage_result"), "policy_rule_ids": state["policy_result"].get("rule_ids", []), "citations": citations, "evidence_present": state["claim"].get("evidence_present", []), "missing_information": state["claim"].get("evidence_missing", []), "estimate": state["estimate"], "recommendation": recommendation, "status": "preliminary_only"}
    # Persist one idempotent review request that preserves this recommendation.
    key = f"day40-{state['claim_id']}-{state['execution_id']}"
    review = create_review_request(key, state["claim_id"], recommendation, report["summary"], [f"{item['document_id']}:{item['section']}" for item in citations])
    # Append the review-required event without streaming report internals.
    events = list(state.get("events", [])) + assessment_progress(state["claim_id"], state["execution_id"], ["specialists_completed", "review_required"])
    # Return the report and request so the next node can pause for a human.
    return {"report": report, "review_request": review, "status": "awaiting_review", "events": events}


# Pause the graph with a resumable checkpoint until a reviewer supplies a decision.
def await_human_review_node(state: AssessmentState) -> dict[str, Any]:
    # Interrupt with a compact review package, not hidden reasoning.
    reviewer_input = interrupt({"review_id": state["review_request"]["review_id"], "report": state["report"], "accepted_decisions": ["approve", "override", "request_more_information"]})
    # Store the value passed to Command(resume=...) when the graph continues.
    return {"reviewer_input": reviewer_input}


# Validate and persist the human decision, preserving the original recommendation.
def apply_human_decision_node(state: AssessmentState) -> dict[str, Any]:
    # Read the supplied human decision data from the resumed graph state.
    decision = state["reviewer_input"]
    # Apply the validated decision to the separate audit ledger.
    recorded = record_review_decision(state["review_request"]["review_id"], decision["decision"], decision["reviewer_id"], decision["reason"], decision.get("new_recommendation"), decision.get("missing_items"))
    # Read the complete audit timeline after the new decision is committed.
    audit = review_audit(state["review_request"]["review_id"])
    # Add a final safe progress event after review is stored.
    events = list(state.get("events", [])) + assessment_progress(state["claim_id"], state["execution_id"], ["completed"])
    # Keep the original recommendation and reviewer outcome separate in state.
    return {"reviewer_decision": recorded, "audit": audit, "status": recorded["new_status"], "events": events}


# Compile one bounded graph with a review interrupt and a local checkpointer.
def build_assessment_graph(checkpointer=None):
    # Create the typed graph using the explicit state contract above.
    builder = StateGraph(AssessmentState)
    # Register one function per visible and testable workflow step.
    builder.add_node("load_claim", load_claim_node)
    builder.add_node("check_policy", check_policy_node)
    builder.add_node("retrieve_evidence", retrieve_evidence_node)
    builder.add_node("calculate_estimate", estimate_node)
    builder.add_node("prepare_report", specialist_report_node)
    builder.add_node("await_human_review", await_human_review_node)
    builder.add_node("apply_human_decision", apply_human_decision_node)
    # Start by loading the claim record.
    builder.add_edge(START, "load_claim")
    # Stop for unknown claims before any follow-up call.
    builder.add_conditional_edges("load_claim", after_claim, {"continue": "check_policy", "stop": END})
    # Run deterministic policy, evidence, estimate, and report steps in order.
    builder.add_edge("check_policy", "retrieve_evidence")
    builder.add_edge("retrieve_evidence", "calculate_estimate")
    builder.add_edge("calculate_estimate", "prepare_report")
    # Pause the workflow before any reviewer decision is recorded.
    builder.add_edge("prepare_report", "await_human_review")
    builder.add_edge("await_human_review", "apply_human_decision")
    builder.add_edge("apply_human_decision", END)
    # Use a caller checkpointer or an in-memory one for this local lesson.
    return builder.compile(checkpointer=checkpointer or MemorySaver())


# Run the full workflow, pause, apply a supplied reviewer action, and resume.
def run_release_demo(claim_id: str, decision: dict[str, str], execution_id: str = "day40-demo") -> dict[str, Any]:
    # Compile one graph with an in-memory checkpoint for this demonstration.
    graph = build_assessment_graph()
    # Use one stable thread ID for pause and resume of the same graph run.
    config = {"configurable": {"thread_id": execution_id}}
    # Start the assessment and stop when it reaches the review interrupt.
    paused = graph.invoke({"claim_id": claim_id, "execution_id": execution_id}, config)
    # Reject an unexpected path that skipped the required human review pause.
    if not paused.get("__interrupt__"):
        return {"ok": False, "state": paused, "paused": False}
    # Resume the same checkpoint with a separately supplied reviewer action.
    resumed = graph.invoke(Command(resume=decision), config)
    # Return the final report, events, audit, and traceable review decision.
    return {"ok": True, "paused": True, "report": resumed["report"], "status": resumed["status"], "events": resumed["events"], "review_request": resumed["review_request"], "reviewer_decision": resumed["reviewer_decision"], "audit": resumed["audit"]}
