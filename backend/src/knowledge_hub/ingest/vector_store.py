from langchain_chroma import Chroma

from knowledge_hub.config.settings import CHROMA_PATH
from knowledge_hub.ingest.embeddings import make_embeddings

CLAIMS_COLLECTION = "knowledgehub_claims"


def open_vector_store(embeddings=None) -> Chroma:
    """Open the persistent claims index for indexing or retrieval."""
    CHROMA_PATH.mkdir(parents=True, exist_ok=True)
    return Chroma(
        collection_name=CLAIMS_COLLECTION,
        embedding_function=embeddings or make_embeddings(),
        persist_directory=str(CHROMA_PATH),
    )


def replace_collection(chunks, embeddings, ids) -> None:
    """Rebuild the claims collection without duplicating existing chunks."""
    store = open_vector_store(embeddings)
    existing = store.get(include=[])
    if existing["ids"]:
        store.delete(ids=existing["ids"])
    if chunks:
        store.add_documents(chunks, ids=ids)
