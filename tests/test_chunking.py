# Import pytest for checking expected input errors.
import pytest
# Import the LangChain document type used by the chunking helpers.
from langchain_core.documents import Document
# Import recursive chunking to verify size validation and metadata retention.
from knowledge_hub.ingest.chunking import recursive_chunks

# Check that invalid overlap is rejected with a readable error.
def test_recursive_chunks_reject_invalid_overlap():
    # Prepare a short in-memory document without an API call.
    document = Document(page_content="A short policy.", metadata={"source_id": "sample.txt"})
    # Confirm that overlap equal to chunk size is invalid.
    with pytest.raises(ValueError):
        recursive_chunks([document], chunk_size=10, chunk_overlap=10)

# Check that metadata is copied to each output chunk.
def test_recursive_chunks_keep_source_metadata():
    # Prepare text long enough to create multiple chunks.
    document = Document(page_content="A sentence. " * 30, metadata={"source_id": "sample.txt", "page_number": 1})
    # Split the document with a small, valid configuration.
    chunks = recursive_chunks([document], chunk_size=40, chunk_overlap=5)
    # Ensure splitting happened and every piece retains provenance.
    assert chunks
    assert all(chunk.metadata["source_id"] == "sample.txt" for chunk in chunks)
