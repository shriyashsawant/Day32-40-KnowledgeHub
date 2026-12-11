"""Rebuild the dedicated Chroma index from the synthetic PDF originals."""

# Import JSON for a compact machine-readable ingestion report.
import json
# Import paths for stable dataset and storage locations.
from pathlib import Path
# Import Chroma and LangChain documents for local vector persistence.
from langchain_chroma import Chroma
from langchain_core.documents import Document
# Reuse the project phase PDF loader and simple recursive chunker.
from knowledge_hub.ingest.chunking import recursive_chunks
from knowledge_hub.ingest.loaders import load_one_file
# Reuse settings, source manifest and the configured Gemini embedding provider.
from knowledge_hub.data.claims_data import load_json
from knowledge_hub.config.settings import CHROMA_PATH, EMBEDDING_MODEL
from knowledge_hub.ingest.vector_store import make_embeddings

# Find the project's cleaned fictional claims pack.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
PACK_ROOT = PROJECT_ROOT / "data" / "KnowledgeHub_Synthetic_Data_Pack"
COLLECTION_NAME = "knowledgehub_claims"


# Load PDF originals and attach each record's manifest metadata to every page.
def load_claims_pdfs() -> list[Document]:
    # Read stable document metadata from the included dataset manifest.
    manifest = load_json("metadata/document_metadata.json")
    # Collect page documents in consistent manifest order.
    documents = []
    for record in manifest:
        # Resolve the original PDF only; TXT mirrors remain out of the corpus.
        pdf_path = PACK_ROOT / record["file_pdf"]
        # Keep parsed page text and page numbers from the shared PDF loader.
        for page in load_one_file(pdf_path):
            # Copy loader metadata before attaching source-of-truth manifest fields.
            metadata = dict(page.metadata)
            # Carry the required source type, access level, version, and department.
            metadata.update({key: record[key] for key in ("document_id", "source_type", "title", "version", "department", "access_level")})
            metadata["source_group"] = record.get("access_level", "shared")
            # Use the manifest document ID as the stable evaluation source ID.
            metadata["source_id"] = record["document_id"]
            # Preserve all available lifecycle dates without inventing null values.
            for date_field in ("effective_date", "expiry_date", "created_date"):
                if record.get(date_field) is not None:
                    metadata[date_field] = str(record[date_field])
            # Keep page provenance available through retrieval and citations.
            metadata["section"] = str(metadata.get("page_number", 1))
            # Store the page with its normalized metadata.
            documents.append(Document(page_content=page.page_content, metadata=metadata))
    # Return all successfully parsed source pages.
    return documents


# Replace and verify the dedicated claims collection in persistent Chroma.
def main() -> None:
    # Load the synthetic PDF pages and source metadata.
    documents = load_claims_pdfs()
    # Stop when the expected source package is missing or empty.
    if not documents:
        raise RuntimeError("No synthetic PDF pages were loaded from the Pavan data pack")
    # Split pages into small overlapping passages while copying metadata.
    chunks = recursive_chunks(documents, chunk_size=700, chunk_overlap=100)
    # Use the same configured model for indexing and later search.
    embeddings = make_embeddings()
    # Open a dedicated collection so existing project phase examples stay intact.
    store = Chroma(collection_name=COLLECTION_NAME, embedding_function=embeddings, persist_directory=str(CHROMA_PATH))
    # Delete prior rows first so a repeated run creates no duplicates.
    existing = store.get(include=[])
    if existing.get("ids"):
        store.delete(ids=existing["ids"])
    # Build deterministic IDs by source document and sequential chunk index.
    next_index = {}
    chunk_ids = []
    for chunk in chunks:
        # Track a separate index for each source document.
        document_id = chunk.metadata["document_id"]
        index = next_index.get(document_id, 0)
        next_index[document_id] = index + 1
        # Append the stable document-scoped identifier.
        chunk_ids.append(f"{document_id}-chunk-{index}")
    # Persist chunk text, metadata, and Gemini vectors.
    store.add_documents(chunks, ids=chunk_ids)
    # Reopen the named collection to verify local persistence.
    reopened = Chroma(collection_name=COLLECTION_NAME, embedding_function=embeddings, persist_directory=str(CHROMA_PATH))
    # Retrieve one known procedure passage after reopening.
    retrieved = reopened.similarity_search("documents required before surveyor inspection", k=1)
    # Count source documents by their manifest category.
    source_counts = {kind: sum(1 for item in load_json("metadata/document_metadata.json") if item["source_type"] == kind) for kind in ("policy", "sop", "historical_claim")}
    # Print counts, persistence status, and one page citation.
    print(json.dumps({"collection": COLLECTION_NAME, "source_documents": sum(source_counts.values()), "source_counts": source_counts, "pages": len(documents), "chunks": len(chunks), "embedding_model": EMBEDDING_MODEL, "persist_path": str(CHROMA_PATH), "reopened_and_retrieved": bool(retrieved), "citation": {"document_id": retrieved[0].metadata.get("document_id"), "section": retrieved[0].metadata.get("section")} if retrieved else None}, indent=2))


# Run the corpus rebuild only when called from the command line.
if __name__ == "__main__":
    # Start the repeatable ingestion and surface actionable errors.
    main()
