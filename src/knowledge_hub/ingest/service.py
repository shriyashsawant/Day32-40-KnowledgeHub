# Keep path handling consistent across operating systems.
from pathlib import Path
# Import the standard LangChain document type for type hints.
from langchain_core.documents import Document
# Import the available chunking strategies.
from knowledge_hub.ingest.chunking import recursive_chunks, semantic_chunks
# Import the folder loader and its failure report.
from knowledge_hub.ingest.loaders import load_folder
# Import configured project defaults and collection details.
from knowledge_hub.config.settings import CHROMA_COLLECTION, CHROMA_PATH, CHUNK_OVERLAP, CHUNK_SIZE, CHUNKING_STRATEGY, EMBEDDING_MODEL
# Import the embedding and Chroma helpers.
from knowledge_hub.ingest.vector_store import make_embeddings, open_vector_store, replace_collection

# Ingest a folder and return a compact, reproducible report.
def ingest_folder(folder_path: Path, strategy: str = CHUNKING_STRATEGY, chunk_size: int = CHUNK_SIZE, chunk_overlap: int = CHUNK_OVERLAP) -> dict:
    # Load supported files and keep track of any file-level failures.
    documents, failures = load_folder(folder_path)
    # Tell the user when no supported document could be read.
    if not documents:
        raise ValueError("No supported documents were loaded; check the folder and failure report")
    # Build the shared Gemini embedding provider used for semantic splitting and indexing.
    embeddings = make_embeddings()
    # Select recursive splitting for the simple and inexpensive default.
    if strategy == "recursive":
        chunks = recursive_chunks(documents, chunk_size, chunk_overlap)
    # Select the sentence-embedding experiment when explicitly requested.
    elif strategy == "semantic":
        chunks = semantic_chunks(documents, embeddings)
    # Reject misspelled strategies with a useful message.
    else:
        raise ValueError("strategy must be 'recursive' or 'semantic'")
    # Persist each final chunk as a text record with metadata and one vector.
    store = replace_collection(chunks, embeddings)
    # Reopen the same persistent collection to verify the on-disk configuration.
    reopened_store = open_vector_store(embeddings)
    # Search for one sample chunk to prove that the reopened index is usable.
    verification_results = reopened_store.similarity_search(chunks[0].page_content[:160], k=1)
    # Count unique input sources for the report.
    source_count = len({document.metadata.get("source_id") for document in documents})
    # Return counts, configuration, storage path, failures, and persistence evidence.
    return {"files": source_count, "documents_or_pages": len(documents), "chunks": len(chunks), "embedding_model": EMBEDDING_MODEL, "collection": CHROMA_COLLECTION, "persist_path": str(CHROMA_PATH), "strategy": strategy, "reopened_and_searched": bool(verification_results), "failures": failures}

# Search the persistent collection and return source-aware passages.
def search_collection(query: str, limit: int = 4) -> list[tuple[Document, float]]:
    # Reject empty questions before making an embedding API call.
    if not query.strip():
        raise ValueError("Query cannot be empty")
    # Reject a zero or negative result count early.
    if limit < 1:
        raise ValueError("limit must be at least 1")
    # Open the saved collection using the same configured embedding model.
    store = open_vector_store()
    # Return the most similar passages along with their distance scores.
    return store.similarity_search_with_score(query, k=limit)

