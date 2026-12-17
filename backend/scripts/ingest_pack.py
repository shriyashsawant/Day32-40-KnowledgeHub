"""Ingest all KnowledgeHub documents into Chroma.

Loads both:
1. KnowledgeHub_Synthetic_Data_Pack/rag_documents/ PDFs (with metadata from document_metadata.json)
2. sample_docs/ folder (PDF, TXT, Markdown)

Chunks them and persists to the Chroma collection with proper metadata.
"""

import json
from pathlib import Path

from langchain_core.documents import Document
from langchain_community.document_loaders import PyPDFLoader

from knowledge_hub.ingest.chunking import recursive_chunks
from knowledge_hub.ingest.loaders import load_folder
from knowledge_hub.config.settings import CHROMA_COLLECTION, CHROMA_PATH, CHUNK_OVERLAP, CHUNK_SIZE
from knowledge_hub.ingest.embeddings import make_embeddings
from knowledge_hub.ingest.vector_store import open_vector_store, replace_collection

PACK_ROOT = Path("data") / "KnowledgeHub_Synthetic_Data_Pack"
METADATA_FILE = PACK_ROOT / "metadata" / "document_metadata.json"
SAMPLE_DOCS = Path("sample_docs")


def load_manifest() -> list[dict]:
    path = METADATA_FILE
    if not path.is_file():
        raise FileNotFoundError(f"Metadata file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_pack_documents() -> tuple[list[Document], list[str]]:
    """Load all PDFs from rag_documents/ with metadata from the manifest."""
    manifest = load_manifest()
    documents: list[Document] = []
    failures: list[str] = []

    for record in manifest:
        pdf_path = PACK_ROOT / record["file_pdf"]
        if not pdf_path.is_file():
            failures.append(f"{pdf_path}: file not found")
            continue

        try:
            loader = PyPDFLoader(str(pdf_path))
            pages = loader.load()

            for page_index, page in enumerate(pages):
                page.metadata = dict(page.metadata)
                page.metadata["source_id"] = record["document_id"]
                page.metadata["source_type"] = record["source_type"]
                page.metadata["title"] = record["title"]
                page.metadata["version"] = record.get("version", "1.0")
                page.metadata["department"] = record.get("department", "motor_claims")
                page.metadata["access_level"] = record.get("access_level", "shared")
                page.metadata["source_group"] = record.get("access_level", "shared")
                page.metadata["file_name"] = pdf_path.name
                page.metadata["page_number"] = page_index + 1
                for date_field in ("effective_date", "expiry_date", "created_date"):
                    if record.get(date_field) is not None:
                        page.metadata[date_field] = str(record[date_field])
                documents.append(page)

        except Exception as error:
            failures.append(f"{pdf_path}: {error}")

    return documents, failures


def main() -> None:
    pack_docs, pack_failures = load_pack_documents()
    sample_docs, sample_failures = load_folder(SAMPLE_DOCS)

    documents = pack_docs + sample_docs
    failures = pack_failures + sample_failures

    if not documents:
        print("No documents were loaded. Failures:")
        for f in failures:
            print("  -", f)
        return

    print(f"Loaded {len(documents)} pages from {len({d.metadata.get('source_id', d.metadata.get('source', 'unknown')) for d in documents})} documents")
    if failures:
        print("Failures:")
        for f in failures:
            print("  -", f)

    embeddings = make_embeddings()
    chunks = recursive_chunks(documents, CHUNK_SIZE, CHUNK_OVERLAP)
    print(f"Created {len(chunks)} chunks")

    store = replace_collection(chunks, embeddings)
    reopened = open_vector_store(embeddings)
    verification = reopened.similarity_search(chunks[0].page_content[:160], k=1)

    print(f"Collection: {CHROMA_COLLECTION}")
    print(f"Persist path: {CHROMA_PATH}")
    print(f"Reopened and searched: {bool(verification)}")

    records = store.get(include=["metadatas"])
    metas = records.get("metadatas") or []
    source_ids = sorted({m.get("source_id") or m.get("source", "unknown") for m in metas if m})
    print(f"\nDocuments now in Chroma ({len(source_ids)}):")
    for sid in source_ids:
        print("  -", sid)


if __name__ == "__main__":
    main()
