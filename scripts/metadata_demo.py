# Import argparse to let a learner run the project phase demonstration with one command.
import argparse
# Import JSON so all result fields are easy to inspect.
import json
# Import project phase session memory and follow-up answer flow.
from knowledge_hub.conversation import ConversationStore, answer_in_session
# Import the small provenance-backed relationship graph.
from knowledge_hub.graph import graph_answer
# Import metadata-filtered multi-source search.
from knowledge_hub.metadata import metadata_search
# Import vector-only search for a simple comparison.
from knowledge_hub.service import search_collection

# Create a command line entry point for the integrated project phase sample.
parser = argparse.ArgumentParser(description="Demonstrate project phase metadata, session history, and graph retrieval.")
# Accept the natural-language follow-up to run through the saved session.
parser.add_argument("--question", default="Does that change for support roles?")
# Accept a session ID so isolation can be demonstrated with different IDs.
parser.add_argument("--session-id", default="metadata-demo")
# Read the requested command line options.
arguments = parser.parse_args()

# Retrieve HR documents with two AND-combined relevance constraints and an access scope.
filtered_results = metadata_search("remote work support", limit=3, filters={"source_group": "shared", "document_type": "employee_policy"}, allowed_groups=["shared"])
# Retrieve across available groups to compare against constrained search.
unfiltered_results = metadata_search("remote work support", limit=3, allowed_groups=["shared", "claims_officer"])
# Create an in-memory history store for isolated sessions.
memory = ConversationStore()
# Add the first topic so the follow-up can resolve the word "that".
memory.add(arguments.session_id, "user", "What is the remote work policy for employees?")
# Answer using the contextualized retrieval query and the original user question.
follow_up = answer_in_session(arguments.session_id, arguments.question, memory, mode="hybrid", limit=3, metadata_filters={"source_group": "hr", "document_type": "employee_policy"}, allowed_groups=["hr"])
# Build a graph-only relationship answer from the hand-checked sample triples.
graph_result = graph_answer("What must Customer Support associates do on coverage days?")
# Retrieve a vector-only baseline for the same relationship-oriented question.
vector_results = search_collection("What must Customer Support associates do on coverage days?", limit=3)
# Gather counts and provenance without dumping full document text.
report = {
    # Identify which original question was used for this run.
    "original_question": arguments.question,
    # Show the exact metadata relevance and access filters used.
    "metadata_filter": {"source_group": "hr", "document_type": "employee_policy", "allowed_groups": ["hr"]},
    # Show the sources returned by the metadata-filtered query.
    "filtered_sources": [document.metadata.get("source_id", "unknown") for document in filtered_results],
    # Show source groups from the unfiltered comparison.
    "unfiltered_groups": [document.metadata.get("source_group", "missing") for document in unfiltered_results],
    # Show the session-aware query and grounded answer.
    "conversation": {"session_id": arguments.session_id, "history_used": follow_up["history_used"], "retrieval_query": follow_up["retrieval_query"], "answer": follow_up["answer"], "sources": follow_up["sources"]},
    # Show the graph answer with every fact's supporting source.
    "graph_answer": graph_result,
    # Show the vector-only baseline source list for comparison.
    "vector_only_sources": [document.metadata.get("source_id", "unknown") for document, _distance in vector_results],
}
# Print one reproducible JSON report for the project phase acceptance criteria.
print(json.dumps(report, indent=2, default=str))
