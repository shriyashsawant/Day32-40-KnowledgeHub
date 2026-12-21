# Expose the service entry points through a normal Python package.
from knowledge_hub.ingest.service import ingest_folder
from knowledge_hub.retrieve.search import search_collection
# Expose the grounded RAG answer flow from the package root.
from knowledge_hub.retrieve.rag import answer_question, rag_answer

# Keep the public import list short and easy to discover.
__all__ = ["ingest_folder", "search_collection", "answer_question", "rag_answer"]

