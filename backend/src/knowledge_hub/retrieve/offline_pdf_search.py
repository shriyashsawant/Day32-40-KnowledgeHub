"""Search the local PDF pack for offline evaluation and assessment demos."""

import re
from typing import Any

from langchain_core.documents import Document
from pypdf import PdfReader

from knowledge_hub.data.claims_data import DATA_ROOT, load_json
from knowledge_hub.retrieve.metadata import permitted_access_levels, permitted_source_types
from knowledge_hub.retrieve.hybrid_search import keyword_search


def search_synthetic_pack(
    query: str, source_types: list[str] | None = None, top_k: int = 5,
    role: str = "claims_officer", document_id: str | None = None,
) -> list[dict[str, Any]]:
    """Offline lexical fallback for release demos when no Chroma index is built."""

    permitted_types = permitted_source_types(query, role, top_k, source_types)
    permitted_levels = permitted_access_levels(role)
    manifest = load_json("metadata/document_metadata.json")
    requested_ids = set(re.findall(r"\b[A-Z]+-\d+\b", query.upper()))
    pages = []
    for record in manifest:
        if record["source_type"] not in permitted_types:
            continue
        if record.get("access_level") not in permitted_levels:
            continue
        if document_id and record["document_id"] != document_id:
            continue
        reader = PdfReader(str(DATA_ROOT / record["file_pdf"]))
        for number, page in enumerate(reader.pages, start=1):
            metadata = {
                "document_id": record["document_id"],
                "title": record["title"],
                "source_type": record["source_type"],
                "section": number,
                "access_level": record["access_level"],
            }
            pages.append(Document(page_content=page.extract_text() or "", metadata=metadata))

    # Search a known policy only inside its own PDF, then keep the relevant pages.
    if document_id:
        matches = keyword_search(pages, query, top_k)
        selected = matches or pages[:top_k]
        return [{**page.metadata, "text": page.page_content} for page in selected]

    # Prefer explicit document IDs, but only within the role's visible pages.
    matches = [page for page in pages if page.metadata["document_id"] in requested_ids]
    if not matches:
        matches = keyword_search(pages, query, top_k)
    return [{**page.metadata, "text": page.page_content[:900]} for page in matches[:top_k]]
