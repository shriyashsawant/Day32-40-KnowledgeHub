"""Live claims RAG retrieval. Filter by role, rank chunks and return cited pages."""

from typing import Any

from knowledge_hub.ingest import vector_store
from knowledge_hub.retrieve.metadata import permitted_source_types
from knowledge_hub.retrieve.hybrid_search import hybrid_search


def search_claim_documents(
    query: str,
    role: str,
    top_k: int = 5,
    source_types: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Search indexed policy/SOP PDFs, restricting historical claims before ranking."""

    permitted_types = permitted_source_types(query, role, top_k, source_types)
    if not permitted_types:
        return []
    store = vector_store.open_vector_store(collection_name=vector_store.CLAIMS_COLLECTION)
    docs = hybrid_search(
        store, query, top_k, metadata_filter={"source_type": {"$in": permitted_types}}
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
    return results[:top_k]
