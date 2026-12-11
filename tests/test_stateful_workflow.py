# Import the graph helpers that make up the project phase ticket-triage exercise.
from knowledge_hub.stateful_workflow import build_ticket_graph, handle_ticket_turn, merge_unique_tags
# Import message objects for valid initial LangGraph message values.
from langchain_core.messages import HumanMessage
# Import the in-memory checkpoint store used for thread-scoped history.
from langgraph.checkpoint.memory import MemorySaver


# Confirm that the custom reducer appends new values only once.
def test_unique_tag_reducer_appends_without_duplicates():
    # Merge one new tag alongside one repeated tag.
    assert merge_unique_tags(["billing", "urgent"], ["urgent", "account"]) == ["billing", "urgent", "account"]


# Confirm that different urgency messages use different handler nodes.
def test_ticket_graph_routes_normal_and_urgent_messages_differently():
    # Compile one deterministic graph without persistent checkpoints.
    graph = build_ticket_graph()
    # Invoke a regular customer request.
    normal = graph.invoke({"messages": [HumanMessage(content="I have a billing question.")], "tags": []})
    # Invoke a request containing an urgent keyword.
    urgent = graph.invoke({"messages": [HumanMessage(content="URGENT: my login is blocked.")], "tags": []})
    # Check the resulting priority and final handler stage.
    assert (normal["priority"], normal["stage"]) == ("normal", "answered")
    assert (urgent["priority"], urgent["stage"]) == ("urgent", "escalated")


# Confirm that a shared thread accumulates messages while scalar priority changes.
def test_checkpointed_ticket_graph_persists_per_thread_and_isolates_threads():
    # Compile the graph with LangGraph's in-memory thread checkpoint store.
    graph = build_ticket_graph(checkpointer=MemorySaver())
    # Send three different customer messages to the same ticket thread.
    first = handle_ticket_turn(graph, "main", "I have a billing question.")
    second = handle_ticket_turn(graph, "main", "URGENT: my login is blocked.")
    third = handle_ticket_turn(graph, "main", "I need a password reset.")
    # Confirm the message channel grows and priority holds only the latest value.
    assert [len(first["messages"]), len(second["messages"]), len(third["messages"])] == [2, 4, 6]
    assert [first["priority"], second["priority"], third["priority"]] == ["normal", "urgent", "normal"]
    # Confirm distinct topics and handler tags accumulate over the three turns.
    assert len(first["tags"]) < len(second["tags"]) < len(third["tags"])
    # Start a new thread and confirm that it contains only its own conversation.
    isolated = handle_ticket_turn(graph, "other", "My delivery is delayed.")
    assert len(isolated["messages"]) == 2
    assert len(isolated["messages"]) < len(third["messages"])
    # Confirm the first thread still retains its own complete conversation.
    assert len(graph.get_state({"configurable": {"thread_id": "main"}}).values["messages"]) == 6
