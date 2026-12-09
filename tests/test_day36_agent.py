# Import JSON support for reading structured tool outputs.
import json
# Import the tool graph and bounded planning helpers under test.
from knowledge_hub.day36_agent import compare_plan_to_fixed_sequence, lookup_claim_coverage, run_bounded_plan, run_tool_agent, validate_plan


# Confirm a single requested lookup follows the agent -> tool -> agent loop.
def test_agent_calls_one_tool_and_returns_its_result():
    # Ask the claim tool for one record from the fictional dataset.
    result = run_tool_agent("Show claim CLM-1003 details")
    # Confirm the tool output, ToolNode trace, and final response are visible.
    assert json.loads(result["tool_results"][0])["claim_id"] == "CLM-1003"
    assert result["trace"] == ["agent", "record_tool_results", "agent", "finish"]
    assert len(result["tool_results"]) == 1


# Confirm a request needing two answers invokes the tools over multiple turns.
def test_agent_handles_a_two_tool_request_end_to_end():
    # Ask one request that needs both claim details and a policy rule check.
    result = run_tool_agent("Review claim CLM-1004 and check coverage.")
    # Confirm each result is returned and the graph visits both tool rounds.
    assert json.loads(result["tool_results"][0])["claim_id"] == "CLM-1004"
    assert json.loads(result["tool_results"][1])["result"] == "needs_review"
    assert result["trace"].count("record_tool_results") == 2
    assert "needs_review" in result["response"]


# Confirm that requests without tool work return a direct assistant response.
def test_agent_finishes_without_a_tool_call_when_no_lookup_is_needed():
    # Use a greeting that does not match either supported lookup.
    result = run_tool_agent("Hello there")
    # Confirm routing ends immediately without adding a tool result.
    assert result["tool_results"] == []
    assert result["trace"] == ["agent", "finish"]
    assert "No lookup was needed" in result["response"]


# Confirm unknown order IDs and small step budgets have controlled outcomes.
def test_agent_handles_tool_failure_and_step_limit():
    # An unknown claim is reported as a normal controlled tool result.
    failed_lookup = run_tool_agent("Show claim CLM-9999 details")
    assert "error" in json.loads(failed_lookup["tool_results"][0])
    # One allowed agent turn stops before a requested second tool call.
    limited = run_tool_agent("Review claim CLM-1004 and check coverage", max_steps=1)
    assert "maximum agent step count" in limited["response"]
    assert limited["trace"][-1] == "step_limit"


# Confirm the local coverage tool uses the provided structured sample rules.
def test_coverage_tool_uses_synthetic_policy_type_and_date_rules():
    # The comprehensive active case is routed to human review, not approved.
    active = json.loads(lookup_claim_coverage.invoke({"claim_id": "CLM-1004"}))
    assert active["result"] == "needs_review"
    # The third-party-only and expired-policy cases use their supplied rule IDs.
    third_party = json.loads(lookup_claim_coverage.invoke({"claim_id": "CLM-1002"}))
    expired = json.loads(lookup_claim_coverage.invoke({"claim_id": "CLM-1005"}))
    assert third_party["result"] == "not_covered"
    assert expired["result"] == "not_covered"


# Confirm the plan rejects unknown actions and excess steps before execution.
def test_plan_validation_blocks_unknown_actions_and_oversized_plans():
    # An unapproved action cannot execute arbitrary code.
    try:
        validate_plan([{"action": "run_python", "input": "print(1)"}])
    except ValueError as error:
        assert "unsupported plan action" in str(error)
    else:
        raise AssertionError("Expected an unsupported action to be rejected")
    # A plan over the configured maximum is rejected before any step runs.
    too_many = [{"action": "get_claim_details", "input": "CLM-1001"}] * 4
    try:
        run_bounded_plan(too_many, max_plan_steps=3)
    except ValueError as error:
        assert "between 1 and 3 steps" in str(error)
    else:
        raise AssertionError("Expected an oversized plan to be rejected")


# Confirm the structured plan records success and stops on a tool failure.
def test_plan_shows_completed_and_failed_steps_and_compares_to_fixed_sequence():
    # Run one successful detail read followed by an unknown sample claim.
    plan = [
        {"action": "get_claim_details", "input": "CLM-1004"},
        {"action": "lookup_claim_coverage", "input": "CLM-9999"},
    ]
    result = run_bounded_plan(plan)
    # Confirm step status is visible and failure prevents an all-success result.
    assert [step["status"] for step in result["step_status"]] == ["complete", "failed"]
    assert result["complete"] is False
    # The deterministic planned calls match the explicit fixed sequence.
    comparison = compare_plan_to_fixed_sequence([
        {"action": "get_claim_details", "input": "CLM-1004"},
        {"action": "lookup_claim_coverage", "input": "CLM-1004"},
    ])
    assert comparison["same_results"] is True
