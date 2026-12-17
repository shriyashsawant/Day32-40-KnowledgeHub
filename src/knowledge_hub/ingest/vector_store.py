"""Open and rebuild local Chroma collections."""

from langchain_chroma import Chroma

from knowledge_hub.config.settings import CHROMA_COLLECTION, CHROMA_PATH
from knowledge_hub.ingest.embeddings import make_embeddings

CLAIMS_COLLECTION = "knowledgehub_claims"


def open_vector_store(embeddings=None, collection_name=None) -> Chroma:
    CHROMA_PATH.mkdir(parents=True, exist_ok=True)
    return Chroma(
        collection_name=collection_name or CHROMA_COLLECTION,
        embedding_function=embeddings or make_embeddings(),
        persist_directory=str(CHROMA_PATH),
    )


def replace_collection(chunks, embeddings=None, collection_name=None, ids=None) -> Chroma:
    """Replace only the chosen collection so repeated runs do not duplicate chunks."""
    store = open_vector_store(embeddings, collection_name)
    existing = store.get(include=[])
    if existing["ids"]:
        store.delete(ids=existing["ids"])
    if chunks:
        store.add_documents(chunks, ids=ids)
    return store
