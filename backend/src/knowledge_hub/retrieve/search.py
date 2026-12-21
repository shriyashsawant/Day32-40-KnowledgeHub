"""Standalone search command for the generic document collection."""

from langchain_core.documents import Document

from knowledge_hub.ingest import vector_store


def search_collection(query: str, limit: int = 4) -> list[tuple[Document, float]]:
    # Reject empty questions before making an embedding API call.
    if not query.strip():
        raise ValueError("Query cannot be empty")
    # Reject a zero or negative result count early.
    if limit < 1:
        raise ValueError("limit must be at least 1")
    # Open the saved collection using the same configured embedding model.
    store = vector_store.open_vector_store()
    # Return the most similar passages along with their distance scores.
    return store.similarity_search_with_score(query, k=limit)
