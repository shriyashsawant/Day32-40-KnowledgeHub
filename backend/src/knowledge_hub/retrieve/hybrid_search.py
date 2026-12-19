"""Use library retrievers for indexed search and offline PDF evaluation."""

import re

from langchain_classic.retrievers import EnsembleRetriever
from langchain_core.runnables import RunnableLambda
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document


def similarity_search(store, query: str, limit: int, metadata_filter=None) -> list[Document]:
    """Ask Chroma for the closest passages within the allowed documents."""
    return store.similarity_search(query, k=limit, filter=metadata_filter)


def _words(text: str) -> list[str]:
    """Ignore capitalization and punctuation when matching PDF text."""
    return re.findall(r"[a-z0-9]+", text.lower())


def keyword_search(pages: list[Document], query: str, limit: int) -> list[Document]:
    """Rank local pages without an embedding service or an LLM."""
    if not pages:
        return []
    retriever = BM25Retriever.from_documents(pages, preprocess_func=_words, k=limit)
    # BM25 can fill unused slots with pages that contain no query words.
    terms = set(_words(query))
    return [page for page in retriever.invoke(query) if terms.intersection(_words(page.page_content))]


def _load_chunks(store, metadata_filter: dict) -> list[Document]:
    """Read only permitted chunks for BM25, keeping each Chroma ID for fusion."""
    records = store.get(where=metadata_filter, include=["documents", "metadatas"])
    if not records["ids"]:
        if not store.get(include=[])["ids"]:
            raise RuntimeError(
                "Claims document index is empty; run backend.scripts.ingest_claims_pack"
            )
        return []

    # Both searches use Chroma's chunk IDs so identical wording keeps its source.
    return [
        Document(page_content=text, metadata={**metadata, "chunk_id": chunk_id})
        for chunk_id, text, metadata in zip(
            records["ids"], records["documents"], records["metadatas"], strict=True
        )
    ]


def hybrid_search(store, query: str, limit: int, metadata_filter: dict) -> list[Document]:
    """Combine meaning and keyword matches using LangChain reciprocal rank fusion."""
    chunks = _load_chunks(store, metadata_filter)
    if not chunks:
        return []

    def dense_search(question):
        matches = similarity_search(store, question, limit, metadata_filter)
        for doc in matches:
            doc.metadata["chunk_id"] = doc.id
        return matches

    def bm25_search(question):
        return keyword_search(chunks, question, limit)

    retriever = EnsembleRetriever(
        retrievers=[RunnableLambda(dense_search), RunnableLambda(bm25_search)],
        weights=[0.5, 0.5],
        id_key="chunk_id",
        c=60,
    )
    return retriever.invoke(query)
