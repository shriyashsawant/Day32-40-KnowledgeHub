# Retrieval layer: similarity search, metadata filtering, RAG, reliability.
from knowledge_hub.retrieve.metadata import build_access_filter, build_metadata_filter, metadata_search
from knowledge_hub.retrieve.rag import answer_question, build_rag_chain, format_context, rag_answer
from knowledge_hub.retrieve.reliability import citation_fallback
from knowledge_hub.retrieve.hybrid_search import similarity_search

__all__ = [
    "answer_question",
    "build_access_filter",
    "build_metadata_filter",
    "build_rag_chain",
    "citation_fallback",
    "similarity_search",
    "format_context",
    "metadata_search",
    "rag_answer",
]
