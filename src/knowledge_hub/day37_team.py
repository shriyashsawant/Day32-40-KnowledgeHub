# Import operator.add to accumulate the handoff transcript in state.
import operator
import re
# Import Annotated and TypedDict for the shared multi-agent state.
from typing import Annotated, Literal, TypedDict

# Import graph boundaries and the graph builder.
from langgraph.graph import END, START, StateGraph
# Import Command for explicit agent-to-supervisor handoffs.
from langgraph.types import Command
# Import read-only helpers for the repository's fictional claims dataset.
from knowledge_hub.claims_data import get_claim, get_claim_scenario, get_policy


# Describe the fields shared by the supervisor and its three workers.
class TeamState(TypedDict, total=False):
    # Keep the original short request visible to every worker.
    request: str
    # Store facts produced by the Researcher or supplied before the run.
    facts: list[str]
    # Store findings produced by the Analyst.
    findings: list[str]
    # Store the final concise report produced by the Writer.
    report: str
    # Append handoff messages instead of replacing the transcript.
    log: Annotated[list[str], operator.add]


# Choose the next worker from whichever output field is still empty.
def mock_router(state: TeamState) -> str:
    # Research only when the state has no facts yet.
    if not state.get("facts"):
        return "researcher"
    # Analyze facts only when the findings field is still empty.
    if not state.get("findings"):
        return "analyst"
    # Write a report only after findings exist and no report has been made.
    if not state.get("report"):
        return "writer"
    # Finish once the report is present.
    return END


# Let the supervisor make the next explicit worker handoff.
def supervisor(state: TeamState) -> Command[Literal["researcher", "analyst", "writer", END]]:
    # Derive the next step from current state, not from a fixed sequence.
    destination = mock_router(state)
    # Append a visible coordination line before handing control onward.
    return Command(goto=destination, update={"log": [f"Supervisor -> {destination}"]})


# Gather small deterministic facts without calling a model or external service.
def researcher(state: TeamState) -> Command[Literal["supervisor"]]:
    # Read the request that the team is answering.
    request = state.get("request", "the request")
    # Find the requested fictional claim ID or choose the documented sample case.
    claim_id = next(iter(re.findall(r"CLM-\d{4}", request.upper())), "CLM-1004")
    # Look up the claim, its related policy, and the sample routing scenario.
    claim = get_claim(claim_id)
    scenario = get_claim_scenario(claim_id)
    policy = get_policy(claim["policy_number"]) if claim else None
    # Build evidence only from records present in the local synthetic pack.
    if claim is None:
        facts = [f"Sample claim {claim_id} was not found in the fictional dataset."]
    else:
        facts = [f"Claim {claim_id}: {claim['reported_description']} (status: {claim['claim_status']})."]
        facts.append(f"Evidence missing: {', '.join(claim['evidence_missing']) or 'none listed'}.")
        facts.append(f"Policy type: {policy['policy_type'] if policy else 'not found'}; incident date: {claim['incident_date']}.")
        if scenario:
            facts.append(f"Training route: {scenario['expected_route']}; reason: {scenario['reason']}")
    # Add dataset-backed facts, a handoff line, and return to the supervisor.
    return Command(goto="supervisor", update={"facts": facts, "log": ["Researcher gathered two sample facts."]})


# Turn available facts into a short interpretation.
def analyst(state: TeamState) -> Command[Literal["supervisor"]]:
    # Read the current facts, including any facts preloaded by the caller.
    facts = state.get("facts", [])
    # Turn the claim facts into a short review finding without adding new claims.
    findings = [f"Finding: {' '.join(facts)}"]
    # Add findings, a handoff line, and return control to the supervisor.
    return Command(goto="supervisor", update={"findings": findings, "log": ["Analyst converted facts into a finding."]})


# Write the final report using only the analysis already in state.
def writer(state: TeamState) -> Command[Literal["supervisor"]]:
    # Format one short report from the request and available findings.
    report = f"Request: {state.get('request', '')}\n" + "\n".join(state.get("findings", []))
    # Save the report, record the handoff, and return to the supervisor.
    return Command(goto="supervisor", update={"report": report, "log": ["Writer produced the reviewed short report."]})


# Build the supervisor graph and its three deterministic worker agents.
def build_team_graph():
    # Create a graph using the shared fields and append-only transcript reducer.
    builder = StateGraph(TeamState)
    # Register the coordinator and each worker function.
    builder.add_node("supervisor", supervisor)
    builder.add_node("researcher", researcher)
    builder.add_node("analyst", analyst)
    builder.add_node("writer", writer)
    # Begin every request with the supervisor's state-based routing decision.
    builder.add_edge(START, "supervisor")
    # Compile all paths described by the workers' Command destinations.
    return builder.compile()


# Create one ready-to-run graph for notebooks, tests, and the CLI demo.
TEAM_GRAPH = build_team_graph()


# Create a deliberately looping graph to show that recursion limits stop cycles.
def build_looping_graph():
    # Define a tiny loop state with an append-only event trace.
    class LoopState(TypedDict, total=False):
        # Record each visit so the bounded loop can be inspected.
        log: Annotated[list[str], operator.add]

    # Define a node that always returns to itself.
    def loop_forever(state: LoopState) -> Command[Literal["loop_forever"]]:
        # Record a visit and request the same node again.
        return Command(goto="loop_forever", update={"log": ["loop node ran"]})

    # Create the minimal graph and register the self-routing node.
    builder = StateGraph(LoopState)
    builder.add_node("loop_forever", loop_forever)
    # Start in the loop and compile without external services.
    builder.add_edge(START, "loop_forever")
    return builder.compile()
