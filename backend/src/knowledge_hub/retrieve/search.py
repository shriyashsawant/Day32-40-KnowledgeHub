"""Search the role-visible claims index or read the local PDFs offline."""

import re
from typing import Any

from langchain_core.documents import Document
from pypdf import PdfReader

from knowledge_hub.data.claims_data import DATA_ROOT, load_json
from knowledge_hub.ingest import vector_store
from knowledge_hub.retrieve.retrieval import hybrid_search


def _permitted_types(query, role, top_k, source_types):
    """Apply the same visibility rules before indexed and offline search."""
    if role not in {"customer", "claims_officer", "claims_reviewer"}:
        raise PermissionError("role is not authorized for the synthetic corpus")
    if not query.strip() or not 1 <= top_k <= 10:
        raise ValueError("query must be non-empty and top_k must be between 1 and 10")
    role_types = (
        ["policy", "sop", "historical_claim"] if role == "claims_reviewer" else ["policy", "sop"]
    )
    if source_types is not None and not set(source_types).issubset(
        {"policy", "sop", "historical_claim"}
    ):
        raise ValueError("source_types contains an unsupported value")
    return [kind for kind in role_types if source_types is None or kind in source_types]


def search_claim_documents(
    query: str,
    role: str,
    top_k: int = 5,
    source_types: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Search indexed policy/SOP PDFs, restricting historical claims before ranking."""

    permitted_types = _permitted_types(query, role, top_k, source_types)
    if not permitted_types:
        return []
    store = vector_store.open_vector_store(collection_name=vector_store.CLAIMS_COLLECTION)
    records = store.get(include=[])
    if not records.get("ids"):
        raise RuntimeError(
            "Claims document index is empty; run backend.scripts.ingest_claims_pack"
        )
    docs = hybrid_search(
        query,
        limit=top_k,
        candidate_limit=max(20, top_k),
        store=store,
        metadata_filter={"source_type": {"$in": permitted_types}},
    )
    results = []
    seen_pages = set()
    for doc in docs:
        if doc.metadata.get("source_type") not in permitted_types:
            continue
        document_id = doc.metadata.get("document_id", doc.metadata.get("source_id", "unknown"))
        section = doc.metadata.get("section", doc.metadata.get("page_number", "unknown"))
        citation_key = (document_id, str(section))
        if citation_key in seen_pages:
            continue
        seen_pages.add(citation_key)
        results.append(
            {
                "text": doc.page_content[:900],
                "document_id": document_id,
                "source_type": doc.metadata.get("source_type", "unknown"),
                "section": section,
            }
        )
    return results


def search_synthetic_pack(
    query: str, source_types: list[str] | None = None, top_k: int = 5, role: str = "claims_officer"
) -> list[dict[str, Any]]:
    """Offline lexical fallback for release demos when no Chroma index is built."""

    permitted_types = _permitted_types(query, role, top_k, source_types)
    manifest = load_json("metadata/document_metadata.json")
    # An explicit document ID is more specific than shared words like "claim".
    requested_ids = set(re.findall(r"\b[A-Z]+-\d+\b", query.upper()))
    query_terms = set(re.findall(r"[a-z0-9]+", query.casefold()))
    results = []
    for record in manifest:
        kind = record["source_type"]
        if kind not in permitted_types:
            continue
        for page_number, page in enumerate(
            PdfReader(str(DATA_ROOT / record["file_pdf"])).pages, start=1
        ):
            text = page.extract_text() or ""
            score = len(query_terms.intersection(re.findall(r"[a-z0-9]+", text.casefold())))
            if score or record["document_id"] in requested_ids:
                results.append(
                    {
                        "text": text[:900],
                        "document_id": record["document_id"],
                        "title": record["title"],
                        "source_type": kind,
                        "section": page_number,
                        "access_level": record["access_level"],
                        "match_count": score,
                    }
                )
    results.sort(
        key=lambda item: (
            item["document_id"] not in requested_ids,
            -item["match_count"],
            item["document_id"],
            item["section"],
        )
    )
    return results[:top_k]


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
