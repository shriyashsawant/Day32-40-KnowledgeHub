"""Connect claim assessment steps and pause for a reviewer."""

from functools import partial
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from knowledge_hub.claims.assessment_agents import evidence_agent, estimate_agent, policy_agent
from knowledge_hub.claims.assessment_nodes import (
    AssessmentState,
    apply_human_decision_node,
    await_human_review_node,
    load_claim_node,
    report_agent,
)
from knowledge_hub.claims.assessment_supervisor import (
    CHECKS, after_load, next_step, run_specialist, validate_results,
)


MAX_RETRIES = 2
STEP_TIMEOUT = 5.0
MAX_GRAPH_STEPS = 16


def build_assessment_graph(checkpointer=None, *, max_retries=MAX_RETRIES, timeout=STEP_TIMEOUT):
    """Parallel checks, bounded retry rounds, one report and a human decision."""
    if not 0 <= max_retries <= MAX_RETRIES or not 0 < timeout <= STEP_TIMEOUT:
        raise ValueError("Use 0–2 retries and a timeout greater than 0 and at most 5 seconds.")
    builder = StateGraph(AssessmentState)
    builder.add_node("load_claim", load_claim_node)
    builder.add_node("validate_results", validate_results)
    builder.add_node("prepare_report", report_agent)
    builder.add_node("await_human_review", await_human_review_node)
    builder.add_node("apply_human_decision", apply_human_decision_node)

    builder.add_edge(START, "load_claim")
    builder.add_conditional_edges("load_claim", after_load, [*CHECKS, END])
    agents = {
        "policy_agent": policy_agent,
        "evidence_agent": evidence_agent,
        "estimate_agent": estimate_agent,
    }
    for name, agent in agents.items():
        # Bind each specialist here. LangGraph supplies the shared state at runtime.
        node = partial(run_specialist, name=name, agent=agent, timeout=timeout)
        builder.add_node(name, node)
        # One edge per branch lets a retry round finish with fewer than three tasks.
        builder.add_edge(name, "validate_results")
    builder.add_conditional_edges(
        "validate_results", partial(next_step, max_retries=max_retries),
        [*CHECKS, "prepare_report"],
    )
    builder.add_edge("prepare_report", "await_human_review")
    builder.add_edge("await_human_review", "apply_human_decision")
    builder.add_edge("apply_human_decision", END)
    graph = builder.compile(checkpointer=checkpointer or MemorySaver())
    return graph.with_config(recursion_limit=MAX_GRAPH_STEPS)


def run_release_demo(
    claim_id: str, decision: dict[str, str], execution_id: str = "assessment-demo"
) -> dict[str, Any]:
    """Run one assessment and supply a scripted reviewer decision for the demo."""
    graph = build_assessment_graph()
    config = {"configurable": {"thread_id": execution_id}}
    paused = graph.invoke({"claim_id": claim_id, "execution_id": execution_id}, config)
    if not paused.get("__interrupt__"):
        return {"ok": False, "state": paused, "paused": False}
    resumed = graph.invoke(Command(resume=decision), config)
    return {
        "ok": True,
        "paused": True,
        "report": resumed["report"],
        "status": resumed["status"],
        "events": resumed["events"],
        "review_request": resumed["review_request"],
        "reviewer_decision": resumed["reviewer_decision"],
        "audit": resumed["audit"],
    }
