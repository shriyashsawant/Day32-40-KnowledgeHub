# Import the three-agent graph and its deliberately looping example.
from knowledge_hub.day37_team import TEAM_GRAPH, build_looping_graph, mock_router
# Import the graph recursion exception for explicit loop-bound assertions.
from langgraph.errors import GraphRecursionError


# Confirm that routing depends on which output fields are still missing.
def test_supervisor_router_uses_shared_state():
    # Missing facts should send the request to the Researcher.
    assert mock_router({"facts": [], "findings": [], "report": ""}) == "researcher"
    # Existing facts should skip the Researcher and go to the Analyst.
    assert mock_router({"facts": ["fact"], "findings": [], "report": ""}) == "analyst"
    # Existing findings with no report should go to the Writer.
    assert mock_router({"facts": ["fact"], "findings": ["finding"], "report": ""}) == "writer"


# Confirm that worker handoffs build a complete report and append a log.
def test_team_graph_runs_three_workers_and_accumulates_handoff_log():
    # Invoke the team using an entirely local sample request.
    result = TEAM_GRAPH.invoke({"request": "Summarize support response", "facts": [], "findings": [], "report": "", "log": []}, {"recursion_limit": 20})
    # Check that the report exists and all worker handoffs appear in order.
    assert "Finding:" in result["report"]
    assert "CLM-1004" in result["report"]
    assert "police_report_if_required" in result["report"]
    assert result["log"] == ["Supervisor -> researcher", "Researcher gathered two sample facts.", "Supervisor -> analyst", "Analyst converted facts into a finding.", "Supervisor -> writer", "Writer produced the reviewed short report.", "Supervisor -> __end__"]


# Confirm that preloaded facts allow the supervisor to skip research.
def test_team_graph_skips_research_when_facts_are_preloaded():
    # Invoke the graph with one fact supplied in the initial shared state.
    result = TEAM_GRAPH.invoke({"request": "Summarize these facts", "facts": ["A prepared fact."], "findings": [], "report": "", "log": []}, {"recursion_limit": 20})
    # The first handoff must go directly to the Analyst.
    assert result["log"][0] == "Supervisor -> analyst"
    assert not any("Researcher" in entry for entry in result["log"])


# Confirm that the intentionally looping graph stops at its configured limit.
def test_looping_team_graph_raises_graph_recursion_error():
    # Invoke the loop with a short explicit limit and expect the framework error.
    try:
        build_looping_graph().invoke({"log": []}, {"recursion_limit": 5})
    except GraphRecursionError as error:
        # Confirm the caught error explains the configured recursion bound.
        assert "Recursion limit" in str(error)
    else:
        # Fail clearly if a future graph change accidentally hides the loop.
        raise AssertionError("Expected GraphRecursionError from the looping graph")
