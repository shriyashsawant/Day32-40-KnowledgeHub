"""Load, split and index a user-supplied folder of documents."""

from pathlib import Path

from knowledge_hub.config.settings import (
    CHROMA_COLLECTION,
    CHROMA_PATH,
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    CHUNKING_STRATEGY,
    EMBEDDING_MODEL,
)
from knowledge_hub.ingest.chunking import recursive_chunks, semantic_chunks
from knowledge_hub.ingest.embeddings import make_embeddings
from knowledge_hub.ingest.document_loaders import load_folder
from knowledge_hub.ingest.vector_store import CLAIMS_COLLECTION, open_vector_store, replace_collection


def ingest_folder(
    folder_path: Path,
    strategy: str = CHUNKING_STRATEGY,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> dict:
    if CHROMA_COLLECTION == CLAIMS_COLLECTION:
        raise ValueError("Choose a separate CHROMA_COLLECTION for general documents.")
    documents, failures = load_folder(folder_path)
    if not documents:
        raise ValueError("No general documents were loaded. Use backend.scripts.ingest_claims_pack for claims PDFs.")
    embeddings = make_embeddings()
    if strategy == "recursive":
        chunks = recursive_chunks(documents, chunk_size, chunk_overlap)
    elif strategy == "semantic":
        chunks = semantic_chunks(documents, embeddings)
    else:
        raise ValueError("strategy must be 'recursive' or 'semantic'")
    replace_collection(chunks, embeddings)
    reopened_store = open_vector_store(embeddings)
    verification_results = reopened_store.similarity_search(chunks[0].page_content[:160], k=1)
    source_count = len({document.metadata.get("source_id") for document in documents})
    return {
        "files": source_count,
        "documents_or_pages": len(documents),
        "chunks": len(chunks),
        "embedding_model": EMBEDDING_MODEL,
        "collection": CHROMA_COLLECTION,
        "persist_path": str(CHROMA_PATH),
        "strategy": strategy,
        "reopened_and_searched": bool(verification_results),
        "failures": failures,
    }
