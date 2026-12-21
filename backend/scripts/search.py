# Parse command-line options for similarity search.
import argparse
# Import the source-aware retrieval function.
from knowledge_hub.retrieve.standalone_vector_search import search_collection

# Create a parser with one required natural-language query.
parser = argparse.ArgumentParser(description="Search the saved KnowledgeHub collection.")
# Accept the question as one string, including spaces.
parser.add_argument("--query", required=True, help="Question or phrase to search for")
# Allow the user to choose how many passages to display.
parser.add_argument("--limit", type=int, default=4, help="Number of passages to return")
# Read the command-line arguments.
arguments = parser.parse_args()
# Retrieve passages and their similarity distances from Chroma.
results = search_collection(arguments.query, arguments.limit)
# Print each passage with its provenance and distance.
for rank, (document, distance) in enumerate(results, start=1):
    # Display the rank before the passage content.
    print(f"\nResult {rank} (distance={distance:.4f})")
    # Display the source identifier so the result can be checked.
    print(f"Source: {document.metadata.get('source_id', 'unknown')}")
    # Display the page number when available.
    print(f"Page: {document.metadata.get('page_number', 'unknown')}")
    # Display the retrieved chunk text.
    print(document.page_content)

