import pytest
from langchain_core.documents import Document

from knowledge_hub.ingest.chunking import recursive_chunks


def test_recursive_chunks_reject_invalid_overlap():
    document = Document(page_content="A short policy.", metadata={"source_id": "POL-001.pdf"})
    with pytest.raises(ValueError):
        recursive_chunks([document], chunk_size=10, chunk_overlap=10)


def test_recursive_chunks_keep_source_metadata():
    document = Document(page_content="A sentence. " * 30, metadata={"source_id": "POL-001.pdf", "page_number": 1})
    chunks = recursive_chunks([document], chunk_size=40, chunk_overlap=5)
    assert len(chunks) > 1
    assert all(len(chunk.page_content) <= 40 for chunk in chunks)
    assert all(chunk.metadata == document.metadata for chunk in chunks)
