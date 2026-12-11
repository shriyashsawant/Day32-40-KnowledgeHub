# Import pytest for checking expected input errors.
import pytest
# Import the LangChain document type used by the chunking helpers.
from langchain_core.documents import Document
# Import recursive chunking to verify size validation and metadata retention.
from knowledge_hub.ingest.chunking import recursive_chunks
from knowledge_hub.retrieve.retrieval import reciprocal_rank_fusion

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

# Check that RRF combines rankings while retaining only one copy of a passage.
def test_rrf_combines_and_deduplicates_rankings():
    # Prepare one passage that appears in both methods and one unique result.
    dense_only = Document(page_content="Dense result", metadata={"source_id": "dense.txt"})
    shared = Document(page_content="Shared result", metadata={"source_id": "shared.txt"})
    sparse_only = Document(page_content="Sparse result", metadata={"source_id": "sparse.txt"})
    # Fuse two rankings that place the shared passage first and second.
    results = reciprocal_rank_fusion([shared, dense_only], [sparse_only, shared])
    # Check that the shared passage is included once and receives its combined score.
    assert len(results) == 3
    assert results[0].metadata["source_id"] == "shared.txt"
    assert results[0].metadata["rrf_score"] > results[1].metadata["rrf_score"]

