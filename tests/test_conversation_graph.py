# Import pytest for expected input-validation errors.
import pytest
# Import session-aware query helpers.
from knowledge_hub.conversation import ConversationStore, answer_in_session, contextualize_query
# Import the reproducible source-backed graph functions.
from knowledge_hub.graph import graph_answer, neighbors, shortest_path

# Check that a follow-up receives only its session's previous question context.
def test_contextualize_query_uses_previous_user_topic():
    # Create a simple HR conversation history.
    history = [{"role": "user", "content": "What is the remote work policy?"}, {"role": "assistant", "content": "Up to three days."}]
    # Resolve "that" by including the earlier question in the retrieval query.
    assert contextualize_query("Does that change for support roles?", history) == "Earlier question: What is the remote work policy? Follow-up: Does that change for support roles?"

# Check that standalone queries are not unnecessarily rewritten.
def test_contextualize_query_preserves_standalone_question():
    # Keep a specific question as-is even when history exists.
    assert contextualize_query("What is the support schedule?", [{"role": "user", "content": "Earlier"}]) == "What is the support schedule?"

# Check that session histories are isolated from each other.
def test_conversation_store_isolates_sessions():
    # Create one small in-memory store shared by two sessions.
    store = ConversationStore()
    # Add a remote-work topic to only the first session.
    store.add("employee-a", "user", "Remote work policy?")
    # Confirm the second session starts with empty history.
    assert store.get("employee-b") == []
    # Confirm reading the first session returns its own turn.
    assert store.get("employee-a")[0]["content"] == "Remote work policy?"

# Check that a missing session identifier is rejected.
def test_conversation_store_rejects_blank_session():
    # Create the short-history store.
    store = ConversationStore()
    # Require callers to provide a real session ID before storing a turn.
    with pytest.raises(ValueError, match="session_id cannot be empty"):
        store.add(" ", "user", "Question")

# Check that retrieval may add context while answer generation retains the original text.
def test_answer_in_session_keeps_original_question_for_generation():
    # Create a short history with a previous remote-work topic.
    store = ConversationStore()
    # Save the earlier question under one isolated session ID.
    store.add("session-a", "user", "What is the remote work policy?")
    # Capture the original question and contextualized retrieval input passed to the answer function.
    captured = {}
    # Provide a small fake answer function that makes no model or search call.
    def fake_answer(question, **options):
        # Save both query fields so the test can inspect their separate roles.
        captured.update({"question": question, **options})
        # Return the minimum result shape required by the session wrapper.
        return {"answer": "Sample answer", "question": question}
    # Ask a follow-up and run the fake grounded answer function.
    result = answer_in_session("session-a", "Does that change for support roles?", store, answer_fn=fake_answer)
    # Confirm the original wording is still the generation question.
    assert captured["question"] == "Does that change for support roles?"
    # Confirm the retrieval-only query includes the previous topic.
    assert "remote work policy" in captured["retrieval_query"]
    # Confirm the original and retrieval queries remain visible in the report.
    assert result["question"] == captured["question"]

# Check that graph edges retain evidence and source provenance.
def test_graph_neighbors_include_source_and_evidence():
    # Fetch the support associates' outgoing relationship.
    results = neighbors("Customer Support associates")
    # Confirm the edge names its source passage.
    assert results[0]["source"] == "sample_docs/enterprise/hr/remote_work.md"
    # Confirm its evidence can be inspected by a reviewer.
    assert "scheduled coverage days" in results[0]["evidence"]

# Check that breadth-first search returns a reproducible path when one exists.
def test_graph_shortest_path_finds_direct_relation():
    # Find the edge from delayed baggage claims to their required evidence.
    path = shortest_path("Delayed baggage claim", "carrier delay notice and receipts")
    # Confirm exactly one source-backed relation connects the two entities.
    assert len(path) == 1
    # Confirm the relation keeps its original evidence file.
    assert path[0]["source"].endswith("claim_coverage.md")

# Check that unknown graph questions refuse to invent a relationship.
def test_graph_answer_returns_unknown_for_unmatched_question():
    # Ask a question with no matching local triple.
    result = graph_answer("Where is the nearest office?")
    # Confirm the graph returns its explicit insufficient-evidence response.
    assert result["answer"] == "I do not know from the local graph."
