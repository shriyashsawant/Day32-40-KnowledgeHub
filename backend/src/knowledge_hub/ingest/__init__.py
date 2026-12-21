# Ingestion layer: load, chunk, embed, and persist documents.
from knowledge_hub.ingest.chunking import recursive_chunks, semantic_chunks
from knowledge_hub.ingest.embeddings import make_embeddings
from knowledge_hub.ingest.document_loaders import SUPPORTED_SUFFIXES, load_folder, load_one_file
from knowledge_hub.ingest.index_documents import ingest_folder
from knowledge_hub.ingest.vector_store import open_vector_store, replace_collection

__all__ = [
    "SUPPORTED_SUFFIXES",
    "ingest_folder",
    "load_folder",
    "load_one_file",
    "make_embeddings",
    "open_vector_store",
    "recursive_chunks",
    "replace_collection",
    "semantic_chunks",
]
