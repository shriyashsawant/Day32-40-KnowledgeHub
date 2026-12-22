import json
from collections import Counter

from langchain_core.documents import Document

from knowledge_hub.config.settings import CHROMA_PATH, CHUNK_OVERLAP, CHUNK_SIZE, EMBEDDING_MODEL
from knowledge_hub.data.claims_data import DATA_ROOT, load_json
from knowledge_hub.ingest.chunking import recursive_chunks
from knowledge_hub.ingest.embeddings import make_embeddings
from knowledge_hub.ingest.loaders import load_one_file
from knowledge_hub.ingest.vector_store import (
    CLAIMS_COLLECTION,
    open_vector_store,
    replace_collection,
)


def load_claims_pdfs() -> list[Document]:
    """Attach document IDs, access rules and citations from the claims manifest."""
    manifest = load_json("metadata/document_metadata.json")
    documents = []
    for record in manifest:
        pdf_path = DATA_ROOT / record["file_pdf"]
        for page in load_one_file(pdf_path):
            metadata = dict(page.metadata)
            metadata.update(
                {
                    key: record[key]
                    for key in (
                        "document_id",
                        "source_type",
                        "title",
                        "version",
                        "department",
                        "access_level",
                    )
                }
            )
            metadata["source_group"] = record["access_level"]
            metadata["source_id"] = record["document_id"]
            for date_field in ("effective_date", "expiry_date", "created_date"):
                if record.get(date_field) is not None:
                    metadata[date_field] = str(record[date_field])
            metadata["section"] = str(metadata["page_number"])
            documents.append(Document(page_content=page.page_content, metadata=metadata))
    return documents


def main() -> None:
    """Build the claims index and verify retrieval after reopening it."""
    documents = load_claims_pdfs()
    if not documents:
        raise RuntimeError("No pages were loaded from the claims PDFs.")
    chunks = recursive_chunks(documents, chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    embeddings = make_embeddings()
    next_index = {}
    chunk_ids = []
    for chunk in chunks:
        document_id = chunk.metadata["document_id"]
        index = next_index.get(document_id, 0)
        next_index[document_id] = index + 1
        chunk_ids.append(f"{document_id}-chunk-{index}")
    replace_collection(chunks, embeddings, chunk_ids)
    reopened = open_vector_store(embeddings)
    retrieved = reopened.similarity_search("documents required before surveyor inspection", k=1)
    source_counts = Counter(item["source_type"] for item in load_json("metadata/document_metadata.json"))
    print(
        json.dumps(
            {
                "collection": CLAIMS_COLLECTION,
                "source_documents": sum(source_counts.values()),
                "source_counts": source_counts,
                "pages": len(documents),
                "chunks": len(chunks),
                "embedding_model": EMBEDDING_MODEL,
                "persist_path": str(CHROMA_PATH),
                "reopened_and_retrieved": bool(retrieved),
                "citation": {
                    "document_id": retrieved[0].metadata.get("document_id"),
                    "section": retrieved[0].metadata.get("section"),
                }
                if retrieved
                else None,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
