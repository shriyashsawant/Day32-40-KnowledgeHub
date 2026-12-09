# Import the small types used for source-backed relationship records.
from typing import TypedDict

# Describe one simple relationship extracted for the local graph demo.
class Triple(TypedDict):
    # Store the relationship's starting entity.
    subject: str
    # Store the relationship name.
    relation: str
    # Store the relationship's ending entity or value.
    object: str
    # Keep the source file that supports this relationship.
    source: str
    # Keep the supporting text so every edge can be checked.
    evidence: str

# Keep a tiny hand-checked graph so the demo is reproducible and inspectable.
TRIPLES: list[Triple] = [
    # Record the organization-wide remote work allowance from the HR sample.
    {"subject": "Employees", "relation": "may_work_remotely_up_to", "object": "3 days each week", "source": "sample_docs/enterprise/hr/remote_work.md", "evidence": "Employees may work remotely up to three days each week with manager approval."},
    # Record the onsite rule that applies to support associates.
    {"subject": "Customer Support associates", "relation": "must_be_onsite_on", "object": "scheduled coverage days", "source": "sample_docs/enterprise/hr/remote_work.md", "evidence": "Customer Support associates must work onsite on their scheduled coverage days."},
    # Record who approves exceptions so a relationship query can show a path.
    {"subject": "Maya Chen", "relation": "approves", "object": "documented remote work exceptions", "source": "sample_docs/enterprise/hr/remote_work.md", "evidence": "Maya Chen, the People Team lead, approves documented exceptions."},
    # Record a claims relationship from the claims sample policy.
    {"subject": "Delayed baggage", "relation": "has_sample_limit", "object": "500 currency units", "source": "sample_docs/enterprise/claims/claim_coverage.md", "evidence": "The sample travel policy covers delayed baggage up to 500 currency units when the traveler provides a carrier delay notice and receipts."},
    # Record the claims evidence required by the same policy.
    {"subject": "Delayed baggage claim", "relation": "requires", "object": "carrier delay notice and receipts", "source": "sample_docs/enterprise/claims/claim_coverage.md", "evidence": "The sample travel policy covers delayed baggage up to 500 currency units when the traveler provides a carrier delay notice and receipts."},
]

# Return all relationships that start from one entity.
def neighbors(entity: str) -> list[Triple]:
    # Reject a blank entity rather than returning an unhelpful whole graph.
    if not entity.strip():
        raise ValueError("entity cannot be empty")
    # Match entity names without depending on capitalization.
    normalized = entity.casefold()
    # Return copied records so callers cannot mutate the shared example graph.
    return [dict(edge) for edge in TRIPLES if edge["subject"].casefold() == normalized]

# Find the shortest directed relationship path using a simple breadth-first search.
def shortest_path(start: str, target: str) -> list[Triple]:
    # Reject missing endpoints before searching the graph.
    if not start.strip() or not target.strip():
        raise ValueError("start and target entities cannot be empty")
    # Return an empty path when both endpoint names are the same.
    if start.casefold() == target.casefold():
        return []
    # Start a queue with the first entity and no edges traversed yet.
    queue: list[tuple[str, list[Triple]]] = [(start, [])]
    # Track visited entities so cycles cannot create an infinite loop.
    visited = {start.casefold()}
    # Explore each reachable relationship breadth-first.
    while queue:
        # Remove the oldest path from the queue.
        entity, path = queue.pop(0)
        # Visit every outgoing relationship from this entity.
        for edge in neighbors(entity):
            # Extend the path with the next source-backed relationship.
            next_path = path + [edge]
            # Return as soon as the target is reached.
            if edge["object"].casefold() == target.casefold():
                return next_path
            # Add an unvisited destination to the search queue.
            if edge["object"].casefold() not in visited:
                visited.add(edge["object"].casefold())
                queue.append((edge["object"], next_path))
    # Return an empty path when the graph contains no connection.
    return []

# Answer a small relationship question with traceable graph evidence.
def graph_answer(question: str) -> dict:
    # Use a tiny keyword-to-entity map for a deterministic demo.
    normalized = question.casefold()
    # Select the support-role policy relationship when asked about support work.
    if "support" in normalized or "coverage" in normalized:
        facts = neighbors("Customer Support associates")
    # Select the delayed baggage policy facts for claims questions.
    elif "baggage" in normalized or "claim" in normalized:
        facts = neighbors("Delayed baggage") + neighbors("Delayed baggage claim")
    # Return no unsupported relationship for other questions.
    else:
        facts = []
    # Turn each relationship into one plain, source-backed sentence.
    answer_lines = [f"{fact['subject']} {fact['relation'].replace('_', ' ')} {fact['object']} [{fact['source']}]" for fact in facts]
    # Keep the original question and exact evidence in the response object.
    return {"question": question, "answer": " ".join(answer_lines) if answer_lines else "I do not know from the local graph.", "facts": facts}
