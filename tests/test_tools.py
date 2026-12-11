# Import AIMessage to build offline, deterministic model responses.
from langchain_core.messages import AIMessage
# Import typed tool creation and safe execution helpers.
from knowledge_hub.agent import execute_tool_call, run_tool_assistant
# Import deterministic calculator and tool registry.
from knowledge_hub.business_tools import build_tools, calculate, coverage_check
# Import the fixed and LangGraph workflow examples.
from knowledge_hub.workflow import run_business_workflow, run_fixed_workflow

# Provide scripted model responses so tests need no Gemini API calls.
class FakeToolModel:
    # Store the responses that should be returned in sequence.
    def __init__(self, responses):
        # Keep the supplied AI messages and a simple call counter.
        self.responses = list(responses)
        self.calls = 0
    # Behave like a chat model that accepts LangChain tool definitions.
    def bind_tools(self, tools):
        # Return this fake because the scripted messages already include tool calls.
        return self
    # Return the next response that the test has queued.
    def invoke(self, messages):
        # Count every model decision before returning the scripted response.
        self.calls += 1
        # Return the next fake response.
        return self.responses.pop(0)

# Create one visible calculator tool for agent-loop tests.
def calculator_tool():
    # Build the full registry and select the named arithmetic tool.
    return next(tool for tool in build_tools() if tool.name == "calculate")

# Check that the deterministic coverage rule evaluates valid evidence and amount.
def test_coverage_check_returns_structured_eligible_result():
    # Apply the sample rule with all required fields satisfied.
    result = coverage_check("delayed_baggage", 250, True, True)
    # Confirm the independent Python rule approves this sample case.
    assert result["eligible"] is True
    # Confirm the result keeps the individual decisions for auditing.
    assert result["checks"] == {"within_limit": True, "has_delay_notice": True, "has_receipts": True}

# Check that malformed or missing required tool arguments become controlled errors.
def test_missing_tool_argument_returns_validation_error():
    # Build the allowlisted tool map used by the application.
    tools = {"calculate": calculator_tool()}
    # Ask the application to execute a call that omits the required second number.
    result, trace = execute_tool_call("calculate", {"operation": "add", "first": 2}, tools)
    # Confirm validation returns an error object rather than crashing.
    assert "error" in result
    # Confirm the application records both execution and result.
    assert [event["event"] for event in trace] == ["model_tool_call", "application_execution", "tool_result"]

# Check that a model cannot execute an unregistered function name.
def test_unknown_tool_is_rejected_without_execution():
    # Ask the application to execute a name that is not in its allowlist.
    result, trace = execute_tool_call("delete_database", {}, {"calculate": calculator_tool()})
    # Confirm the unavailable tool gets a controlled response.
    assert "not available" in result["error"]
    # Confirm no application-execution trace was emitted for the unknown tool.
    assert [event["event"] for event in trace] == ["model_tool_call", "tool_result"]

# Check that an answer can return without any tool call.
def test_agent_returns_direct_answer_without_tool_call():
    # Create a fake model with one plain-text response.
    model = FakeToolModel([AIMessage(content="A fixed workflow follows known steps.")])
    # Run the agent with one available calculator tool.
    result = run_tool_assistant("What is a fixed workflow?", model=model, tools=[calculator_tool()])
    # Confirm the model's direct answer is returned without tool execution.
    assert result["answer"] == "A fixed workflow follows known steps."
    # Confirm no tool trace was needed.
    assert result["trace"] == []

# Check that tool-call model decisions are executed and their results are returned to the model.
def test_agent_executes_tool_then_returns_model_answer():
    # Script one calculator call followed by a final answer.
    model = FakeToolModel([AIMessage(content="", tool_calls=[{"name": "calculate", "args": {"operation": "add", "first": 2, "second": 3}, "id": "call-1", "type": "tool_call"}]), AIMessage(content="The total is 5.")])
    # Run the bounded loop with a single registered calculator tool.
    result = run_tool_assistant("Add two and three.", model=model, tools=[calculator_tool()], max_steps=2)
    # Confirm the final answer comes after the application returned the tool result.
    assert result["answer"] == "The total is 5."
    # Confirm the model decision, app execution, and tool result are all visible.
    assert [event["event"] for event in result["trace"]] == ["model_tool_call", "application_execution", "tool_result"]
    # Confirm one tool call was executed within the loop.
    assert model.calls == 2

# Check that an unavailable model-requested tool is returned as a controlled tool result.
def test_agent_handles_unknown_tool_request():
    # Script a call to an unavailable tool followed by a final answer.
    model = FakeToolModel([AIMessage(content="", tool_calls=[{"name": "unknown", "args": {}, "id": "call-2", "type": "tool_call"}]), AIMessage(content="That tool is unavailable.")])
    # Run the agent with an allowlist that does not contain the requested name.
    result = run_tool_assistant("Try an unknown operation.", model=model, tools=[calculator_tool()], max_steps=2)
    # Confirm the unknown tool's failure appears in the visible trace.
    assert "not available" in result["trace"][1]["result"]["error"]

# Check that an invalid tool call does not cause unbounded model or app execution.
def test_agent_stops_at_maximum_step_limit():
    # Script a model that keeps requesting the same valid calculator call.
    repeated_call = AIMessage(content="", tool_calls=[{"name": "calculate", "args": {"operation": "multiply", "first": 3, "second": 4}, "id": "call-3", "type": "tool_call"}])
    # Return enough calls to prove the configured limit is respected.
    model = FakeToolModel([repeated_call, repeated_call])
    # Run with a one-step cap so the second response is never requested.
    result = run_tool_assistant("Multiply three by four.", model=model, tools=[calculator_tool()], max_steps=1)
    # Confirm the assistant explicitly reports that its step budget was reached.
    assert result["stopped_by_step_limit"] is True
    # Confirm only one model decision was made.
    assert model.calls == 1

# Check that the conditional LangGraph executes and records state transitions.
def test_langgraph_routes_claim_to_coverage_node():
    # Invoke the compiled graph on a claim request with all evidence present.
    result = run_business_workflow("Check my delayed baggage claim coverage", amount=200, has_delay_notice=True, has_receipts=True)
    # Confirm the correct branch was selected and the policy result is eligible.
    assert result["route"] == "coverage"
    # Confirm the compiled graph reaches the final response node.
    assert result["trace"][-1] == "respond"
    # Confirm the final response reflects the deterministic rule.
    assert "eligible: True" in result["answer"]

# Check that the fixed workflow uses the same deterministic policy function.
def test_fixed_workflow_has_a_visible_deterministic_trace():
    # Run the fixed chain on a remote-work question.
    result = run_fixed_workflow("What is the remote work policy?")
    # Confirm every fixed workflow step is visible to the learner.
    assert result["trace"] == ["normalize", "classify -> remote_work", "policy_lookup", "format_response"]

# Check that a general question does not trigger an irrelevant synthetic lookup.
def test_workflows_skip_business_tools_for_general_question():
    # Run the fixed workflow on a conceptual question.
    fixed = run_fixed_workflow("Why is a fixed workflow easier to audit?")
    # Run the compiled graph on the same general question.
    graph = run_business_workflow("Why is a fixed workflow easier to audit?")
    # Confirm both workflows choose their explicit general path.
    assert fixed["trace"] == ["normalize", "classify -> general", "stop"]
    # Confirm the conditional graph reaches its response node without a business lookup.
    assert graph["route"] == "general"
    # Confirm the general response does not invent a claim or policy result.
    assert graph["answer"] == "No synthetic business lookup was needed for this general question."

# Check that a support-role schedule question is not mistaken for a claims request.
def test_langgraph_routes_support_coverage_days_to_policy():
    # Ask about support staff on scheduled coverage days.
    result = run_business_workflow("What does policy say about support roles on scheduled coverage days?")
    # Confirm the policy branch is chosen instead of claim eligibility.
    assert result["route"] == "policy"

