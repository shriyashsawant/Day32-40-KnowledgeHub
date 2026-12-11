# Import JSON so these teaching notebooks need no notebook-authoring package.
import json
# Import stdout capture so generated notebooks can include visible example output.
import contextlib
# Import output buffering for saved demonstration results.
import io
# Import paths for stable project-relative notebook destinations.
from pathlib import Path

# Find the project root from this script's location.
ROOT = Path(__file__).resolve().parents[1]
# Store the notebooks in the project's existing notebook folder.
NOTEBOOKS = ROOT / "notebooks"


# Make one Markdown notebook cell in the standard Jupyter v4 format.
def markdown(source):
    # Split lines to match the format used by ordinary Jupyter notebooks.
    return {"cell_type": "markdown", "metadata": {}, "source": source.splitlines(keepends=True)}


# Make one Python code cell in the standard Jupyter v4 format.
def code(source):
    # Keep a null execution count until the cell has been run below.
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": source.splitlines(keepends=True)}


# Execute the notebook's plain Python cells and save their printed output.
def execute_cells(cells):
    # Share variables across cells just like a regular notebook kernel.
    namespace = {"__name__": "__main__"}
    # Count only Python cells because Markdown cells do not execute.
    count = 0
    # Run each cell from top to bottom so saved examples are reproducible.
    for cell in cells:
        # Skip narrative cells and focus only on executable Python.
        if cell["cell_type"] != "code":
            continue
        # Increment the visible notebook execution counter.
        count += 1
        # Capture printed output to embed it in the saved notebook.
        buffer = io.StringIO()
        # Execute the cell exactly as a user would in a notebook kernel.
        with contextlib.redirect_stdout(buffer):
            exec("".join(cell["source"]), namespace)
        # Store the execution count for clear top-to-bottom evidence.
        cell["execution_count"] = count
        # Add a stream output only when the code printed something.
        output = buffer.getvalue()
        if output:
            cell["outputs"] = [{"output_type": "stream", "name": "stdout", "text": output.splitlines(keepends=True)}]


# Write the cells and notebook metadata to a .ipynb JSON document.
def save_notebook(filename, cells):
    # Execute first so the notebook opens with representative output saved.
    execute_cells(cells)
    # Set the standard Python kernel metadata expected by JupyterLab.
    notebook = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python", "version": "3.13"}}, "nbformat": 4, "nbformat_minor": 5}
    # Serialize the notebook with readable indentation and a final newline.
    destination = NOTEBOOKS / filename
    destination.write_text(json.dumps(notebook, indent=2) + "\n", encoding="utf-8")
    # Print a short confirmation so the notebook build is easy to verify.
    print(f"Created and executed {destination.relative_to(ROOT)}")


# Describe the project phase goal, graph flow, and exact state behaviors.
state_notebook = [
    markdown("""# project phase — Stateful Ticket Triage with LangGraph

This notebook demonstrates reducers, conditional routing, and thread-scoped persistence with a small support-ticket graph. The same graph compiles with and without a checkpointer. All decisions are deterministic so the output is easy to follow.

```mermaid
flowchart TD
    A[Customer message] --> B[Intake]
    B --> C[Classify latest message]
    C -->|urgent| D[Escalate]
    C -->|normal| E[Auto answer]
    D --> F[END]
    E --> F
    F -. MemorySaver by thread_id .-> G[Saved conversation state]
```

**Field rules:** `messages` uses `add_messages`, `tags` uses a custom append-and-deduplicate reducer, and `priority`/`stage` are plain fields so their newest value overwrites the previous one."""),
    code("""# Import the shared ticket graph, state, and reducer helpers.
from knowledge_hub.stateful_workflow import (
    TicketState,
    build_ticket_graph,
    handle_ticket_turn,
    merge_unique_tags,
)
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import HumanMessage

# Show that the custom tag reducer appends new values and removes duplicates.
print("Custom reducer:", merge_unique_tags(["billing", "urgent"], ["urgent", "account"]))

# Compile a plain graph and a checkpointed graph as required by the lab.
plain_graph = build_ticket_graph()
memory = MemorySaver()
saved_graph = build_ticket_graph(memory)

# Print a Mermaid view that shows the nodes and conditional branch.
print(plain_graph.get_graph().draw_mermaid())"""),
    code("""# Run one ordinary message and one urgent message to show both routes.
normal_state = plain_graph.invoke({"messages": [HumanMessage(content="I have a billing question.")], "tags": []})
urgent_state = plain_graph.invoke({"messages": [HumanMessage(content="URGENT: my login is blocked.")], "tags": []})

# Print the selected route evidence from each run.
print("Normal route:", normal_state["stage"], "priority:", normal_state["priority"])
print("Urgent route:", urgent_state["stage"], "priority:", urgent_state["priority"])"""),
    code("""# Print the initial reducer-aware state before the graph starts.
initial_state = {"messages": [HumanMessage(content="My delivery is delayed.")], "tags": []}
print("Before graph:", initial_state)

# Stream full state values so each node's partial update is visible after merging.
for step_state in plain_graph.stream(initial_state, stream_mode="values"):
    print("After node update:", step_state)"""),
    code("""# Use one thread ID for three follow-up turns so the checkpointer merges state.
main_thread = "ticket-1001"
turns = [
    "I have a billing question.",
    "URGENT: my login is blocked.",
    "I also need a password reset.",
]

# Invoke the same checkpointed graph once per customer message.
for customer_message in turns:
    # Read the complete reducer-merged state after this turn.
    state = handle_ticket_turn(saved_graph, main_thread, customer_message)
    # Print the persistent values after every invocation.
    print(f"messages={len(state['messages'])}, priority={state['priority']}, tags={state['tags']}")"""),
    code("""# Start a separate thread and verify it has only its own message pair.
isolated_state = handle_ticket_turn(saved_graph, "ticket-2002", "My delivery is delayed.")
main_state = saved_graph.get_state({"configurable": {"thread_id": main_thread}}).values
print("Main thread message count:", len(main_state["messages"]))
print("New thread message count:", len(isolated_state["messages"]))
print("New thread customer messages:", [m.content for m in isolated_state["messages"] if isinstance(m, HumanMessage)])

# Print checkpoint history from oldest to newest with the latest stage and priority.
history = list(saved_graph.get_state_history({"configurable": {"thread_id": main_thread}}))
for snapshot in reversed(history):
    values = snapshot.values
    if values:
        print("checkpoint:", values.get("priority"), values.get("stage"))"""),
    markdown("""### What accumulated and what changed

`messages` accumulated because the `add_messages` reducer merges new messages into the thread history. `tags` accumulated because `merge_unique_tags` appends each new tag once and preserves the order in which tags first appeared. `priority` is a plain string with no reducer, so LangGraph replaces its old value with the newest classification. `stage` behaves the same way and describes the latest completed handler. `MemorySaver` stores those merged values under the configured `thread_id`, so a second thread starts with a separate state. The checkpoint history shows snapshots for the same thread and lets us inspect how the latest stage changed over time."""),
    markdown("""## project phase assignments 36.2 and 36.3 — tools and bounded planning

The project also needs a stateful agent/tool loop and a small bounded plan. This second graph uses two dataset-backed tools and LangGraph's real `ToolNode`. It reads fictional claims and policy records from the cleaned synthetic pack in `data/`; its model-shaped object is deterministic and offline so every run is reproducible.

```mermaid
flowchart LR
    A[Typed state + request] --> B[Agent node / bound tools]
    B -->|tool call| C[ToolNode]
    C --> D[Record ToolMessage results]
    D --> B
    B -->|plain answer| E[Finish]
    B -->|step budget| F[Safe stop]
```

The planner accepts only two named actions and a short list of plain text inputs. It validates the whole plan before it calls anything, records `running`, `complete`, or `failed` for each step, and never evaluates arbitrary code."""),
    code("""# Import the compiled tool graph and bounded plan examples.
from knowledge_hub.tool_agent import (
    TOOL_AGENT_GRAPH,
    compare_plan_to_fixed_sequence,
    run_bounded_plan,
    run_tool_agent,
)

# Print the compiled agent/tool graph so its loop and stop routes are visible.
print(TOOL_AGENT_GRAPH.get_graph().draw_mermaid())"""),
    code("""# Demonstrate one-tool, multi-step, and no-tool requests.
one_tool = run_tool_agent("Show claim CLM-1003 details")
two_tools = run_tool_agent("Review claim CLM-1004 and check coverage.")
no_tool = run_tool_agent("Hello there")

# Show the final answers and execution traces for all three paths.
for label, result in [("one tool", one_tool), ("two tools", two_tools), ("no tool", no_tool)]:
    print(label, "=>", result["response"])
    print(" trace:", result["trace"])
    print(" tool results:", result["tool_results"])"""),
    code("""# Demonstrate a controlled sample-data failure and a step-limit stop.
unknown_claim = run_tool_agent("Show claim CLM-9999 details")
short_budget = run_tool_agent("Review claim CLM-1004 and check coverage", max_steps=1)

# Print the visible error result and budget stop rather than a traceback.
print("Unknown claim:", unknown_claim["response"])
print("Step limit:", short_budget["response"], short_budget["trace"])"""),
    code("""# Define a short structured plan that calls both approved tools.
sample_plan = [
    {"action": "get_claim_details", "input": "CLM-1004"},
    {"action": "lookup_claim_coverage", "input": "CLM-1004"},
]

# Execute the plan and compare it with the same fixed sequence of calls.
planned_result = run_bounded_plan(sample_plan)
comparison = compare_plan_to_fixed_sequence(sample_plan)
print("Step status:", planned_result["step_status"])
print("Same result as fixed sequence:", comparison["same_results"])"""),
    markdown("""### project phase acceptance check

- **36.1:** `TicketState` and `AgentState` use explicit `TypedDict` fields; messages and traces append with reducers, while scalar values replace.
- **36.2:** two tools are bound, `ToolNode` executes calls, the graph returns results to the agent, and normal/failure/step-limit routes are visible.
- **36.3:** plans are structured and validated, only allow-listed deterministic tools run, step status is recorded, and the result is compared with a fixed sequence.
- **Increment:** the notebook demonstrates single-tool, multi-step, no-tool, unknown-claim failure, and step-limit requests using the fictional claims pack.

The demo data is synthetic and the model adapter is intentionally offline. Replace it with an API-backed model only after the request and tool contracts are understood; do not place keys in the notebook."""),
]


# Describe the project phase team design and why routing depends on shared state.
team_notebook = [
    markdown("""# project phase — Three-Agent Research and Report Team

The Supervisor coordinates three deterministic workers. Every worker returns to the Supervisor, which checks the shared state and decides the next step. The Researcher uses claim, policy, and scenario rows from the local synthetic dataset; no model key or network access is needed.

```mermaid
flowchart LR
    S[Supervisor checks state] -->|facts missing| R[Researcher]
    S -->|findings missing| A[Analyst]
    S -->|report missing| W[Writer]
    S -->|report exists| E[END]
    R --> S
    A --> S
    W --> S
```

The `log` field uses `operator.add`, so each handoff adds a line instead of replacing the previous transcript."""),
    code("""# Import the shared team state, graph, and bounded-loop example.
from knowledge_hub.agent_team import TEAM_GRAPH, build_looping_graph
from langgraph.errors import GraphRecursionError

# Run one complete research-to-report request over the sample claim pack.
request = {"request": "Review claim CLM-1004 and summarize the available evidence.", "facts": [], "findings": [], "report": "", "log": []}
result = TEAM_GRAPH.invoke(request, {"recursion_limit": 20})

# Print the handoff transcript in its exact execution order.
print("\\n".join(result["log"]))
print("\\nFinal report:\\n" + result["report"])"""),
    code("""# Stream node updates so each supervisor and worker execution is visible.
for update in TEAM_GRAPH.stream(request, {"recursion_limit": 20}, stream_mode="updates"):
    # Print the node name and its update fields for a compact live trace.
    print("node update:", list(update))"""),
    code("""# Preload facts to prove that the Supervisor routes from state.
preloaded_request = {
    "request": "Summarize the prepared review for claim CLM-1004.",
    "facts": ["Claim CLM-1004 has a low-speed collision description and missing police-report-if-required evidence."],
    "findings": [],
    "report": "",
    "log": [],
}
preloaded_result = TEAM_GRAPH.invoke(preloaded_request, {"recursion_limit": 20})

# Print the transcript and prove that the Researcher was skipped.
print("\\n".join(preloaded_result["log"]))
print("Researcher skipped:", not any("Researcher" in line for line in preloaded_result["log"]))"""),
    code("""# Run a graph that intentionally loops and catch LangGraph's recursion guard.
loop_graph = build_looping_graph()
try:
    # A small explicit limit makes the loop terminate as a handled error.
    loop_graph.invoke({"log": []}, {"recursion_limit": 5})
except GraphRecursionError as error:
    # Print the error so the notebook visibly demonstrates safe loop bounds.
    print("Caught GraphRecursionError:", str(error).splitlines()[0])"""),
    markdown("""### Reflection

The supervisor pattern fits this task because one coordinator can inspect each shared field and make every handoff visible. A network pattern gives workers more freedom to message one another directly, but it can make it harder to see who owns the next step. Here, deterministic supervisor routing keeps the report sequence easy to audit and test. If the Analyst found that a fact was missing, the supervisor could route back to the Researcher by checking a new `needs_more_facts` field. That would add a loop, so the run should keep an explicit recursion limit. The append-only log records each attempt, including any second research pass. This design favors predictable coordination over autonomous peer negotiation."""),
]


# Generate both exact filenames requested by the portal assignments.
if __name__ == "__main__":
    # Create the project phase notebook and save its executed example outputs.
    save_notebook("state_and_tools.ipynb", state_notebook)
    # Create the project phase notebook and save its executed example outputs.
    save_notebook("agent_team.ipynb", team_notebook)
