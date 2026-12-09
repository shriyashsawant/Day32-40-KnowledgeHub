# Import TypedDict for a readable state shape shared by every graph node.
from typing import TypedDict
# Import LangGraph's start/end markers and state graph builder.
from langgraph.graph import END, START, StateGraph
# Import the pure deterministic business rules used by the nodes.
from knowledge_hub.business_tools import coverage_check, policy_lookup

# Describe the small state passed from node to node.
class WorkflowState(TypedDict, total=False):
    # Keep the request that entered the workflow.
    question: str
    # Keep the chosen branch in a reviewer-visible field.
    route: str
    # Keep optional synthetic claim data for the coverage branch.
    claim_type: str
    # Keep the requested amount for the coverage branch.
    amount: float
    # Keep evidence flags for the sample coverage rule.
    has_delay_notice: bool
    # Keep receipt evidence for the sample coverage rule.
    has_receipts: bool
    # Keep the structured result from a business node.
    result: dict
    # Keep each node transition for a simple execution trace.
    trace: list[str]
    # Keep the final user-facing response.
    answer: str

# Record a simple deterministic route decision.
def _route_node(state: WorkflowState) -> WorkflowState:
    # Read the user's request once in lowercase for simple intent matching.
    question = state["question"].casefold()
    # Choose the coverage branch when the question is about claims or coverage.
    # Route explicit claim or claims-coverage language to the deterministic rule.
    if "claim" in question or ("coverage" in question and "support" not in question and "remote" not in question):
        route = "coverage"
    # Route remote-work or support-role policy questions to the policy lookup.
    elif "remote" in question or "support" in question or "policy" in question:
        route = "policy"
    # Keep unrelated questions in a safe no-business-tool path.
    else:
        route = "general"
    # Return only the fields changed by this node.
    return {"route": route, "trace": state.get("trace", []) + [f"route -> {route}"]}

# Look up one synthetic policy in the fixed workflow branch.
def _policy_node(state: WorkflowState) -> WorkflowState:
    # Choose the remote policy for work questions and baggage otherwise.
    policy_name = "remote_work" if "remote" in state["question"].casefold() or "support" in state["question"].casefold() else "delayed_baggage"
    # Apply the pure policy lookup function to create the result.
    result = policy_lookup(policy_name)
    # Return the result and a trace row while preserving graph state.
    return {"result": result, "trace": state.get("trace", []) + [f"policy_lookup({policy_name})"]}

# Evaluate sample claim eligibility with explicit input values.
def _coverage_node(state: WorkflowState) -> WorkflowState:
    # Call the deterministic policy function with the values in graph state.
    result = coverage_check(state.get("claim_type", "delayed_baggage"), state.get("amount", 0), state.get("has_delay_notice", False), state.get("has_receipts", False))
    # Return the structured decision and a trace row.
    return {"result": result, "trace": state.get("trace", []) + ["coverage_check"]}

# Format a short, stable response from the selected workflow result.
def _respond_node(state: WorkflowState) -> WorkflowState:
    # Read the previously selected result as a regular dictionary.
    result = state.get("result", {})
    # Use an eligibility result when this request took the coverage branch.
    if state.get("route") == "coverage":
        answer = f"Sample claim eligible: {result.get('eligible', False)}. {result.get('note', '')}"
    # Explain that a general question did not need a synthetic business lookup.
    elif state.get("route") == "general":
        answer = "No synthetic business lookup was needed for this general question."
    # Otherwise state that the policy record was looked up.
    else:
        answer = f"Policy lookup: {result.get('policy', 'unknown')}; source: {result.get('source', 'unknown')}."
    # Return the response and final transition trace.
    return {"answer": answer, "trace": state.get("trace", []) + ["respond"]}

# Choose the next workflow node from the route already stored in state.
def _choose_next(state: WorkflowState) -> str:
    # Send coverage questions to the deterministic coverage node.
    if state.get("route") == "coverage":
        return "coverage"
    # End at the shared response node when no business-specific branch is needed.
    if state.get("route") == "general":
        return "general"
    # Send every other request to the fixed policy lookup node.
    return "policy"

# Create and compile a small visible state graph at module load time.
def build_business_workflow():
    # Create a graph whose state follows the typed mapping above.
    graph = StateGraph(WorkflowState)
    # Register the route decision node.
    graph.add_node("route", _route_node)
    # Register the synthetic policy lookup node.
    graph.add_node("policy", _policy_node)
    # Register the deterministic coverage calculation node.
    graph.add_node("coverage", _coverage_node)
    # Register the final response node.
    graph.add_node("respond", _respond_node)
    # Start every request at the route node.
    graph.add_edge(START, "route")
    # Route to one of two deterministic business paths.
    graph.add_conditional_edges("route", _choose_next, {"policy": "policy", "coverage": "coverage", "general": "respond"})
    # Send both business paths to the same response formatter.
    graph.add_edge("policy", "respond")
    # Send both business paths to the same response formatter.
    graph.add_edge("coverage", "respond")
    # Stop the workflow after formatting its answer.
    graph.add_edge("respond", END)
    # Compile the graph so it can be invoked with an initial state.
    return graph.compile()

# Build the compiled graph once so repeated requests do not rebuild its nodes.
BUSINESS_WORKFLOW = build_business_workflow()

# Run a fixed sequence of ordinary Python steps for the workflow comparison.
def run_fixed_workflow(question: str) -> dict:
    # Reject an empty request rather than running a meaningless workflow.
    if not question.strip():
        raise ValueError("question cannot be empty")
    # Always run the same normalize, classify, lookup, and format sequence.
    normalized = question.strip()
    # Read the request in lowercase for a predictable fixed classification.
    lowered = normalized.casefold()
    # Stop cleanly when no business-policy step is needed.
    if not any(word in lowered for word in ("remote", "support", "policy", "claim", "coverage")):
        return {"question": question, "answer": "No business tool was needed for this general question.", "trace": ["normalize", "classify -> general", "stop"], "result": None}
    # Choose the appropriate synthetic lookup with deterministic application rules.
    policy_name = "remote_work" if "remote" in lowered or "support" in lowered or "policy" in lowered else "delayed_baggage"
    # Execute the selected pure policy lookup.
    result = policy_lookup(policy_name)
    # Return each fixed step in order so the chain can be compared with an agent.
    return {"question": question, "answer": f"Policy lookup: {result['policy']} from {result['source']}.", "trace": ["normalize", f"classify -> {policy_name}", "policy_lookup", "format_response"], "result": result}

# Invoke the compiled graph and return its final state and transition trace.
def run_business_workflow(question: str, **inputs) -> dict:
    # Reject an empty request before invoking the graph.
    if not question.strip():
        raise ValueError("question cannot be empty")
    # Pass the question and any typed sample fields as the initial graph state.
    return BUSINESS_WORKFLOW.invoke({"question": question, "trace": [], **inputs})
