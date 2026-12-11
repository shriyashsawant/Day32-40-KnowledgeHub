# Configuration layer: project settings and environment variables.
from knowledge_hub.config.settings import (
    CHAT_MODEL,
    CHROMA_COLLECTION,
    CHROMA_PATH,
    CHUNKING_STRATEGY,
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    EMBEDDING_MODEL,
    PROJECT_ROOT,
)

__all__ = [
    "CHAT_MODEL",
    "CHROMA_COLLECTION",
    "CHROMA_PATH",
    "CHUNKING_STRATEGY",
    "CHUNK_OVERLAP",
    "CHUNK_SIZE",
    "EMBEDDING_MODEL",
    "PROJECT_ROOT",
]
