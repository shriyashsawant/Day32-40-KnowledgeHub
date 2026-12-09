# Import Annotated so each state field can declare how updates combine.
from typing import Annotated, Any, TypedDict

# Import LangGraph's checkpoint store for thread-scoped memory.
from langgraph.checkpoint.memory import MemorySaver
# Import the standard reducer that appends messages by message ID.
from langgraph.graph.message import add_messages
# Import graph boundaries and the state graph builder.
from langgraph.graph import END, START, StateGraph
# Import LangChain message types used by the teaching example.
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage


# Append new tags while preserving their first-seen order and removing duplicates.
def merge_unique_tags(old: list[str], new: list[str]) -> list[str]:
    # Copy the existing tags so the reducer never mutates an earlier checkpoint.
    merged = list(old)
    # Add only tags that are not already present.
    for tag in new:
        # Keep each tag once, in the order it first appeared.
        if tag not in merged:
            merged.append(tag)
    # Return the new merged list to LangGraph.
    return merged


# Describe the ticket state shared by the intake, classifier, and handlers.
class TicketState(TypedDict, total=False):
    # Use LangGraph's message reducer so each turn adds to conversation history.
    messages: Annotated[list[BaseMessage], add_messages]
    # Store only the newest priority because no reducer is attached.
    priority: str
    # Accumulate distinct tags with the small custom reducer above.
    tags: Annotated[list[str], merge_unique_tags]
    # Store the most recent stage for simple status inspection.
    stage: str


# Mark the incoming customer turn as received.
def intake(state: TicketState) -> dict[str, Any]:
    # Return only changed fields so LangGraph keeps the rest of the state.
    return {"stage": "intake", "tags": ["ticket_received"]}


# Assign urgency from the latest human message using clear keyword rules.
def classify(state: TicketState) -> dict[str, Any]:
    # Find the newest customer message and make keyword checks case-insensitive.
    latest = next((message.content for message in reversed(state.get("messages", [])) if isinstance(message, HumanMessage)), "")
    # Treat these explicit words as urgent for the deterministic demo.
    urgent_words = ("urgent", "critical", "immediately", "down", "blocked")
    # Set the priority based on whether any urgent word appears.
    priority = "urgent" if any(word in str(latest).casefold() for word in urgent_words) else "normal"
    # Choose one simple topic label so each example turn adds useful state.
    topic = next((word for word in ("billing", "login", "password", "account", "delivery") if word in str(latest).casefold()), "general")
    # Return the new priority, a topic tag, and the current stage.
    return {"priority": priority, "tags": [f"priority:{priority}", f"topic:{topic}"], "stage": "classified"}


# Route urgent tickets to escalation and all other tickets to a simple response.
def route_ticket(state: TicketState) -> str:
    # Select the escalation node only for urgent priority.
    return "escalate" if state.get("priority") == "urgent" else "auto_answer"


# Add an explicit human-review message for urgent tickets.
def escalate(state: TicketState) -> dict[str, Any]:
    # Create a stable assistant message that remains easy to inspect.
    reply = AIMessage(content="This ticket is urgent and has been sent to a human support specialist.")
    # Add one response, one unique handler tag, and the final stage.
    return {"messages": [reply], "tags": ["handled:escalate"], "stage": "escalated"}


# Give a safe acknowledgement for ordinary tickets.
def auto_answer(state: TicketState) -> dict[str, Any]:
    # Create a short deterministic acknowledgement for the normal path.
    reply = AIMessage(content="Thanks for contacting support. Your ticket is recorded for the support team.")
    # Add one response, one unique handler tag, and the final stage.
    return {"messages": [reply], "tags": ["handled:auto_answer"], "stage": "answered"}


# Build the ticket graph and optionally attach an in-memory checkpoint saver.
def build_ticket_graph(checkpointer=None):
    # Create the graph using the reducer-aware ticket state definition.
    builder = StateGraph(TicketState)
    # Register the small functions as named graph nodes.
    builder.add_node("intake", intake)
    builder.add_node("classify", classify)
    builder.add_node("escalate", escalate)
    builder.add_node("auto_answer", auto_answer)
    # Start with intake and then classify the latest customer message.
    builder.add_edge(START, "intake")
    builder.add_edge("intake", "classify")
    # Make the priority decide which terminal handler runs.
    builder.add_conditional_edges("classify", route_ticket, {"escalate": "escalate", "auto_answer": "auto_answer"})
    # End after either handler has added its response.
    builder.add_edge("escalate", END)
    builder.add_edge("auto_answer", END)
    # Compile with the supplied checkpointer or without persistence.
    return builder.compile(checkpointer=checkpointer)


# Create both forms requested in the assignment for side-by-side inspection.
TICKET_GRAPH_WITHOUT_CHECKPOINT = build_ticket_graph()
TICKET_MEMORY = MemorySaver()
TICKET_GRAPH_WITH_CHECKPOINT = build_ticket_graph(TICKET_MEMORY)


# Run one customer turn on the shared thread and return its merged state.
def handle_ticket_turn(graph, thread_id: str, message: str) -> dict[str, Any]:
    # Require a thread name so checkpointed turns cannot share an accidental default.
    if not thread_id.strip():
        raise ValueError("thread_id cannot be empty")
    # Require a real customer message before invoking the graph.
    if not message.strip():
        raise ValueError("message cannot be empty")
    # Pass this new turn and the thread config to LangGraph.
    graph.invoke({"messages": [HumanMessage(content=message)], "tags": []}, {"configurable": {"thread_id": thread_id}})
    # Read back the full reducer-merged state stored for this thread.
    return graph.get_state({"configurable": {"thread_id": thread_id}}).values
