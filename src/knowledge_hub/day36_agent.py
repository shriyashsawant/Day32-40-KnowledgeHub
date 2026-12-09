"""Small offline examples for the Day 36 agent and planning assignments."""

# Import typed state helpers and the reducer annotation.
import operator
import re
import json
from datetime import date
from typing import Annotated, Any, TypedDict

# Import message objects, including the tool result message type.
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
# Import the simple LangChain tool decorator.
from langchain_core.tools import tool
# Import the current LangGraph prebuilt node that executes model-requested tools.
from langgraph.prebuilt import ToolNode
# Import graph boundaries and the typed state graph builder.
from langgraph.graph import END, START, StateGraph
# Import the standard message append reducer directly.
from langgraph.graph.message import add_messages
# Import the framework error raised when graph execution exceeds its bound.
from langgraph.errors import GraphRecursionError
# Import functions that read the repository's local fictional claim dataset.
from knowledge_hub.claims_data import get_claim, get_policy, load_json


# Describe the first dataset-backed tool in a way LangGraph can execute.
@tool
def get_claim_details(claim_id: str) -> str:
    """Read one fictional sample claim from the cleaned dataset."""
    # Find the requested claim row in the local structured data file.
    claim = get_claim(claim_id)
    # Return a controlled tool error when the requested sample ID is unknown.
    if claim is None:
        return json.dumps({"error": f"Claim {claim_id} was not found in the sample data."})
    # Return the full fictional row as JSON for the next graph step.
    return json.dumps(claim, sort_keys=True)


# Describe the second dataset-backed tool used for the tool-calling loop.
@tool
def lookup_claim_coverage(claim_id: str) -> str:
    """Apply the sample policy-date and coverage rules to one fictional claim."""
    # Read the claim data needed to find its linked synthetic policy record.
    claim = get_claim(claim_id)
    # Return an error as ordinary tool output for an unknown claim identifier.
    if claim is None:
        return json.dumps({"error": f"Claim {claim_id} was not found in the sample data."})
    # Find the claim's associated policy using its policy number.
    policy = get_policy(claim["policy_number"])
    # Keep missing policy rows as a controlled data error.
    if policy is None:
        return json.dumps({"error": f"Policy {claim['policy_number']} was not found in the sample data."})
    # Load the explicit synthetic rule reasons supplied with the data pack.
    rules = load_json("structured_data/coverage_rules.json")["rules"]
    # Return the rule reason for one rule identifier in the dataset.
    reason_for = lambda rule_id: next(rule["reason"] for rule in rules if rule["rule_id"] == rule_id)
    # Convert the three ISO dates into comparable calendar values.
    incident = date.fromisoformat(claim["incident_date"])
    effective = date.fromisoformat(policy["effective_date"])
    expiry = date.fromisoformat(policy["expiry_date"])
    # Start with a conservative review outcome for unmatched cases.
    result = "needs_review"
    reason = "Ambiguous or unmatched sample case; send it to a human reviewer."
    # Mark incidents outside the recorded policy period for review as not covered.
    if incident < effective or incident > expiry:
        result = "not_covered"
        reason = reason_for("PERIOD-001")
    # Check cancellation only when the policy has a recorded cancellation date.
    elif policy.get("cancelled_effective_date") and incident >= date.fromisoformat(policy["cancelled_effective_date"]):
        result = "not_covered"
        reason = reason_for("CANCEL-001")
    # Apply the provided third-party-only rule to own-vehicle damage cases.
    elif policy["policy_type"] == "third_party_only":
        result = "not_covered"
        reason = reason_for("TP-OWN-001")
    # Route active comprehensive policy cases to review instead of auto-approving.
    elif policy["policy_type"] == "comprehensive":
        result = "needs_review"
        reason = reason_for("OD-ACC-001")
    # Return the decision and its source IDs as a structured JSON string.
    return json.dumps({"claim_id": claim_id, "policy_number": policy["policy_number"], "result": result, "reason": reason, "rule_set_id": load_json("structured_data/coverage_rules.json")["rule_set_id"]}, sort_keys=True)


# Keep the approved dataset tools in one obvious place.
DAY36_TOOLS = [get_claim_details, lookup_claim_coverage]


# Describe the agent state shared by the model node and tool node.
class AgentState(TypedDict, total=False):
    # Keep the customer request in a normal replace-on-update field.
    request: str
    # Use LangGraph's standard reducer to append new conversation messages.
    messages: Annotated[list[BaseMessage], add_messages]
    # Keep the current action explicit for easy inspection.
    action: str
    # Append tool outputs from every tool round.
    tool_results: Annotated[list[str], operator.add]
    # Append a readable trace of the node-by-node run.
    trace: Annotated[list[str], operator.add]
    # Count model turns to enforce a small explicit step budget.
    step_count: int
    # Store the final answer or a controlled stop message.
    response: str
    # Store an optional step budget supplied by the caller.
    max_steps: int


# Provide a tiny offline model with the same bind_tools/invoke shape as a chat model.
class SampleToolCallingModel:
    # Save the tools passed to bind_tools so this demo shows the standard pattern.
    def __init__(self, tools: list[Any] | None = None):
        # Keep bound tool names for explicit allow-list checks.
        self.tools = tools or []

    # Return a model instance that has the requested tools bound to it.
    def bind_tools(self, tools: list[Any]) -> "SampleToolCallingModel":
        # Create a new instance rather than changing global model state.
        return SampleToolCallingModel(tools)

    # Produce one tool call or one final response from the conversation.
    def invoke(self, messages: list[BaseMessage]) -> AIMessage:
        # Find the customer's original request in the accumulated messages.
        request = next((str(item.content).casefold() for item in messages if isinstance(item, HumanMessage)), "")
        # Collect tool names already called so the demo can show two agent turns.
        completed = {item.name for item in messages if isinstance(item, ToolMessage)}
        # Decide which claim tools the request asks for.
        wanted = []
        # Find the dataset's CLM identifier, or use its named default example.
        claim_id = next(iter(re.findall(r"CLM-\d{4}", request.upper())), "CLM-1004")
        # Ask for claim details whenever a claim is mentioned.
        if "claim" in request or "clm-" in request:
            wanted.append(("get_claim_details", {"claim_id": claim_id}))
        # Ask for coverage after claim details when the request needs both steps.
        if any(word in request for word in ("coverage", "covered", "eligible")):
            wanted.append(("lookup_claim_coverage", {"claim_id": claim_id}))
        # Select the first requested tool that has not returned a result yet.
        next_tool = next((item for item in wanted if item[0] not in completed), None)
        # Return a safe, explicit tool call when one is needed.
        if next_tool and any(tool.name == next_tool[0] for tool in self.tools):
            name, arguments = next_tool
            return AIMessage(content="", tool_calls=[{"name": name, "args": arguments, "id": f"call_{len(completed) + 1}", "type": "tool_call"}])
        # Otherwise answer directly using available dataset results or acknowledge.
        results = [str(item.content) for item in messages if isinstance(item, ToolMessage)]
        answer = " ".join(results) if results else "No lookup was needed. I can help inspect a sample motor claim."
        # Return a normal assistant message so tools_condition routes to the end.
        return AIMessage(content=answer)


# Define which deterministic model object the graph uses for its offline run.
BOUND_SAMPLE_MODEL = SampleToolCallingModel().bind_tools(DAY36_TOOLS)


# Create a model node that updates state without mutating the incoming object.
def agent_node(state: AgentState) -> dict[str, Any]:
    # Reuse the accumulated conversation and add the request only on its first turn.
    messages = list(state.get("messages", []))
    # Prepare the first customer message as a graph update as well as model input.
    new_messages: list[BaseMessage] = []
    if not messages:
        first_message = HumanMessage(content=state.get("request", ""))
        messages.append(first_message)
        new_messages.append(first_message)
    # Ask the bound model for either a tool call or its final answer.
    answer = BOUND_SAMPLE_MODEL.invoke(messages)
    # Return only changed fields, with a visible node trace and step count.
    return {"messages": new_messages + [answer], "action": "tool" if answer.tool_calls else "answer", "step_count": state.get("step_count", 0) + 1, "trace": ["agent"]}


# Copy any new ToolMessages into the explicit result list and trace.
def record_tool_results(state: AgentState) -> dict[str, Any]:
    # Select only tool results that are not already recorded in the state list.
    known = list(state.get("tool_results", []))
    new_results = [item.content for item in state.get("messages", []) if isinstance(item, ToolMessage) and item.content not in known]
    # Return the new result and a trace label for the tool execution stage.
    return {"tool_results": new_results, "trace": ["record_tool_results"]}


# Route tool requests to ToolNode unless the configured step limit is reached.
def route_agent(state: AgentState) -> str:
    # Stop safely when a model keeps requesting more tool rounds than allowed.
    if state.get("step_count", 0) >= state.get("max_steps", 4) and state.get("action") == "tool":
        return "step_limit"
    # Use LangGraph's standard routing helper for tool calls and final answers.
    return "tools" if state.get("action") == "tool" else END


# Add an explicit terminal response when the model reaches its step budget.
def step_limit_node(state: AgentState) -> dict[str, Any]:
    # Keep the reason visible instead of failing with a hidden infinite loop.
    return {"response": "Stopped safely: the maximum agent step count was reached.", "trace": ["step_limit"]}


# Copy the final assistant message into a simple response field for callers.
def finish_node(state: AgentState) -> dict[str, Any]:
    # Find the latest assistant message, which is the final answer in this route.
    final_message = next((item for item in reversed(state.get("messages", [])) if isinstance(item, AIMessage) and not item.tool_calls), None)
    # Keep a clear fallback if a malformed state has no final assistant message.
    response = str(final_message.content) if final_message else "No final answer was produced."
    # Store the response and mark the visible end of the trace.
    return {"response": response, "trace": ["finish"]}


# Compile the small standard agent -> tools -> agent -> end graph.
def build_tool_agent_graph():
    # Create the graph with append reducers for conversation, results, and trace.
    builder = StateGraph(AgentState)
    # Register the agent, real LangGraph ToolNode, result recorder, and stop nodes.
    builder.add_node("agent", agent_node)
    builder.add_node("tools", ToolNode(DAY36_TOOLS))
    builder.add_node("record_tool_results", record_tool_results)
    builder.add_node("step_limit", step_limit_node)
    builder.add_node("finish", finish_node)
    # Start with the agent's first decision.
    builder.add_edge(START, "agent")
    # Route tool calls through ToolNode and plain answers to the finish node.
    builder.add_conditional_edges("agent", route_agent, {"tools": "tools", "step_limit": "step_limit", END: "finish"})
    # Return tool results to the agent for another decision.
    builder.add_edge("tools", "record_tool_results")
    builder.add_edge("record_tool_results", "agent")
    # End both the normal response and safe budget paths.
    builder.add_edge("finish", END)
    builder.add_edge("step_limit", END)
    # Return a ready-to-run compiled graph.
    return builder.compile()


# Build the graph once for the notebook demo and the small runner below.
TOOL_AGENT_GRAPH = build_tool_agent_graph()


# Invoke the compiled graph and convert framework step-limit failures to a safe result.
def run_tool_agent(request: str, max_steps: int = 4) -> AgentState:
    # Reject empty requests and non-positive budgets before starting graph execution.
    if not request.strip():
        raise ValueError("request cannot be empty")
    if max_steps < 1:
        raise ValueError("max_steps must be at least 1")
    # Start with fresh state so independent runs do not share hidden data.
    initial: AgentState = {"request": request, "messages": [], "tool_results": [], "trace": [], "step_count": 0, "max_steps": max_steps}
    try:
        # Invoke with a generous graph recursion bound; the explicit state limit does the real work.
        return TOOL_AGENT_GRAPH.invoke(initial, {"recursion_limit": max(10, max_steps * 5)})
    except GraphRecursionError:
        # Return a controlled response if graph execution ever hits its framework guard.
        initial["response"] = "Stopped safely: LangGraph's recursion guard was reached."
        initial["trace"].append("recursion_guard")
        return initial


# Define the only dataset actions the bounded planner is allowed to run.
ALLOWED_PLAN_ACTIONS = {"get_claim_details", "lookup_claim_coverage"}


# Validate a small structured plan before any action is run.
def validate_plan(plan: list[dict[str, str]], max_plan_steps: int = 3) -> None:
    # Reject empty or overlong plans so the workflow has a clear step bound.
    if not plan or len(plan) > max_plan_steps:
        raise ValueError(f"plan must contain between 1 and {max_plan_steps} steps")
    # Ensure every step uses an approved deterministic tool and has simple arguments.
    for step in plan:
        if step.get("action") not in ALLOWED_PLAN_ACTIONS:
            raise ValueError(f"unsupported plan action: {step.get('action')}")
        if not isinstance(step.get("input"), str):
            raise ValueError("each plan step input must be text")


# Execute approved plan steps in order and keep each step's status visible.
def run_bounded_plan(plan: list[dict[str, str]], max_plan_steps: int = 3) -> dict[str, Any]:
    # Validate all plan items before performing any of them.
    validate_plan(plan, max_plan_steps=max_plan_steps)
    # Map the two approved names to their deterministic callable tools.
    actions = {"get_claim_details": get_claim_details, "lookup_claim_coverage": lookup_claim_coverage}
    # Create a separate status row for each step as it runs.
    step_status = []
    for step in plan:
        # Mark the current fixed tool call as running before invoking it.
        row = {"action": step["action"], "input": step["input"], "status": "running", "result": ""}
        step_status.append(row)
        try:
            # Run only the approved tool selected by the validated plan.
            result = actions[step["action"]].invoke({"claim_id": step["input"]})
            # Store the returned JSON text and mark ordinary results as successful.
            row["result"] = str(result)
            row["status"] = "failed" if '"error"' in str(result) else "complete"
        except Exception as error:
            # Convert unexpected tool failures into a visible failed step.
            row["result"] = f"ERROR: {error}"
            row["status"] = "failed"
            break
        # Stop the plan as soon as a tool returns a controlled failure result.
        if row["status"] == "failed":
            break
    # Synthesize only from completed or failed plan results.
    response = " ".join(row["result"] for row in step_status)
    # Return the structured plan trace for inspection and testing.
    return {"plan": plan, "step_status": step_status, "response": response, "complete": all(row["status"] == "complete" for row in step_status)}


# Compare a generated plan with the same actions written as a fixed sequence.
def compare_plan_to_fixed_sequence(plan: list[dict[str, str]]) -> dict[str, Any]:
    # Run the validated plan using its small action list.
    planned = run_bounded_plan(plan)
    # Map approved actions to tools for the explicit fixed-sequence baseline.
    actions = {"get_claim_details": get_claim_details, "lookup_claim_coverage": lookup_claim_coverage}
    # Execute the same ordered calls explicitly as a simple baseline.
    fixed = [actions[item["action"]].invoke({"claim_id": item["input"]}) for item in plan]
    # Return both results and state the practical difference plainly.
    return {"planned_results": [row["result"] for row in planned["step_status"]], "fixed_results": fixed, "same_results": [row["result"] for row in planned["step_status"]] == fixed}
