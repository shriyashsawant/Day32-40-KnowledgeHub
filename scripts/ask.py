# Parse the question and retrieval options from the command line.
import argparse
# Import the integrated grounded-answer function.
from knowledge_hub.retrieve.rag import answer_question

# Create a small command-line interface for grounded question answering.
parser = argparse.ArgumentParser(description="Ask a source-grounded question about your documents.")
# Accept the original question as a required command-line value.
parser.add_argument("--question", required=True, help="Question to answer from the indexed documents")
# Let a learner compare dense, sparse, or hybrid retrieval.
parser.add_argument("--mode", choices=["dense", "sparse", "hybrid"], default="hybrid")
# Read the user's command-line choices.
arguments = parser.parse_args()
# Retrieve passages and generate a grounded answer from the selected pipeline.
result = answer_question(arguments.question, mode=arguments.mode)
# Print the answer first so it is easy to read.
print("Answer:", result["answer"])
# Print the sources that were supplied to the answer model.
print("\nSources:")
# Display one citation at a time.
for source in result["sources"]:
    # Show the source path and page number for verification.
    print(f"- {source['source']} (page {source['page']})")
# Print a debug view of the retrieved passages and their ranking metadata.
print("\nRetrieved chunks:")
# Display each selected passage used in the prompt.
for document in result["retrieved_chunks"]:
    # Keep the provenance and score next to the passage preview.
    print(document.metadata, document.page_content[:240])

