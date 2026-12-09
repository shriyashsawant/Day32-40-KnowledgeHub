# Expose the service entry points through a normal Python package.
from knowledge_hub.service import ingest_folder, search_collection
# Expose Day 33's grounded RAG answer flow from the package root.
from knowledge_hub.rag import answer_question, rag_answer

# Keep the public import list short and easy to discover.
__all__ = ["ingest_folder", "search_collection", "answer_question", "rag_answer"]

