"""Combine semantic similarity and exact keyword matches over the same permitted documents."""

import re
from copy import deepcopy
from langchain_core.documents import Document
from rank_bm25 import BM25Okapi
from knowledge_hub.ingest.vector_store import open_vector_store


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", text.lower())


def document_key(document: Document) -> tuple[str, str, str]:
    return (str(document.metadata.get("source_id", "")), str(document.metadata.get("page_number", "")), document.page_content)


def dense_search(question: str, limit: int = 8, store=None, metadata_filter: dict | None = None) -> list[Document]:
    vector_store = store or open_vector_store()
    matches = vector_store.similarity_search_with_score(question, k=limit, filter=metadata_filter)
    documents = []
    for document, distance in matches:
        result = deepcopy(document)
        result.metadata["dense_distance"] = float(distance)
        documents.append(result)
    return documents


def sparse_search(question: str, limit: int = 8, store=None, metadata_filter: dict | None = None) -> list[Document]:
    vector_store = store or open_vector_store()
    records = vector_store.get(include=["documents", "metadatas"], where=metadata_filter)
    texts = records.get("documents") or []
    metadatas = records.get("metadatas") or []
    tokenized_corpus = [tokenize(text or "") for text in texts]
    if not tokenized_corpus or not any(tokenized_corpus):
        return []
    index = BM25Okapi(tokenized_corpus)
    query_words = tokenize(question)
    if not query_words:
        return []
    scores = index.get_scores(query_words)
    ranked_rows = sorted(range(len(scores)), key=lambda row: scores[row], reverse=True)
    documents = []
    # Tiny corpora can give BM25 negative IDF values, so a positive-score
    # threshold would incorrectly discard every useful result.
    query_terms = set(query_words)
    for row in ranked_rows:
        if not query_terms.intersection(tokenized_corpus[row]):
            continue
        document = Document(page_content=texts[row] or "", metadata=dict(metadatas[row] or {}))
        document.metadata["bm25_score"] = float(scores[row])
        documents.append(document)
        if len(documents) >= limit:
            break
    return documents


def reciprocal_rank_fusion(*ranked_lists: list[Document], rank_constant: int = 60) -> list[Document]:
    """Add 1 / (60 + rank) by default so distance and BM25 scores need no common scale."""
    merged = {}
    fused_scores = {}
    for ranked_list in ranked_lists:
        for rank, document in enumerate(ranked_list, start=1):
            key = document_key(document)
            merged.setdefault(key, deepcopy(document))
            fused_scores[key] = fused_scores.get(key, 0.0) + 1.0 / (rank_constant + rank)
    ordered_keys = sorted(fused_scores, key=fused_scores.get, reverse=True)
    results = []
    for key in ordered_keys:
        document = merged[key]
        document.metadata["rrf_score"] = fused_scores[key]
        results.append(document)
    return results


def hybrid_search(question: str, limit: int = 8, candidate_limit: int = 20, store=None, metadata_filter: dict | None = None) -> list[Document]:
    vector_store = store or open_vector_store()
    dense_results = dense_search(question, candidate_limit, vector_store, metadata_filter)
    sparse_results = sparse_search(question, candidate_limit, vector_store, metadata_filter)
    combined = reciprocal_rank_fusion(dense_results, sparse_results)
    return combined[:limit]

