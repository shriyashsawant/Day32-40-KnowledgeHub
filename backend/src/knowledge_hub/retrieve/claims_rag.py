"""Live claims RAG retrieval. Filter by role, rank chunks and return cited pages."""

from typing import Any

from knowledge_hub.ingest import vector_store
from knowledge_hub.retrieve.metadata import permitted_access_levels, permitted_source_types
from knowledge_hub.retrieve.hybrid_search import hybrid_search, similarity_search


def search_claim_documents(
    query: str,
    role: str,
    top_k: int = 5,
    source_types: list[str] | None = None,
    document_ids: list[str] | None = None,
    retrieval_mode: str = "hybrid",
) -> list[dict[str, Any]]:
    """Search indexed policy/SOP PDFs, restricting historical claims before ranking."""

    permitted_types = permitted_source_types(query, role, top_k, source_types)
    if not permitted_types or document_ids == []:
        return []
    permitted_levels = permitted_access_levels(role)
    store = vector_store.open_vector_store(collection_name=vector_store.CLAIMS_COLLECTION)
    filters = [
        {"source_type": {"$in": permitted_types}},
        {"access_level": {"$in": list(permitted_levels)}},
    ]
    if document_ids:
        filters.append({"document_id": {"$in": document_ids}})
    metadata_filter = {"$and": filters}
    if retrieval_mode == "dense":
        docs = similarity_search(store, query, top_k, metadata_filter=metadata_filter)
    elif retrieval_mode == "hybrid":
        docs = hybrid_search(store, query, top_k, metadata_filter=metadata_filter)
    else:
        raise ValueError("retrieval_mode must be 'dense' or 'hybrid'")
    pages = {}
    for doc in docs:
        if (doc.metadata.get("source_type") not in permitted_types
                or doc.metadata.get("access_level") not in permitted_levels):
            continue
        document_id = doc.metadata.get("document_id", doc.metadata.get("source_id", "unknown"))
        section = doc.metadata.get("section", doc.metadata.get("page_number", "unknown"))
        citation_key = (document_id, str(section))
        if citation_key in pages:
            if document_ids:
                pages[citation_key]["text"] += "\n" + doc.page_content
            continue
        pages[citation_key] = {
            "text": doc.page_content[:900],
            "document_id": document_id,
            "source_type": doc.metadata["source_type"],
            "section": section,
        }
    return list(pages.values())[:top_k]
