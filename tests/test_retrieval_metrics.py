# Import LangChain's document type for small local ranking examples.
from langchain_core.documents import Document
# Import deterministic project phase metric functions.
from knowledge_hub.evaluation import average_precision, recall_at_k, reciprocal_rank
# Import pytest's helper for safe floating-point comparisons.
import pytest

# Check that recall counts relevant sources, not multiple chunks from one source.
def test_recall_at_k_counts_distinct_sources():
    # Prepare two chunks from one relevant source.
    results = [
        Document(page_content="First chunk", metadata={"source_id": "policy.md"}),
        Document(page_content="Second chunk", metadata={"source_id": "policy.md"}),
    ]
    # Confirm only one of two expected sources has been found.
    assert recall_at_k({"policy.md", "shipping.txt"}, results, 5) == 0.5

# Check that reciprocal rank returns the first relevant result's reciprocal.
def test_reciprocal_rank_uses_first_relevant_result():
    # Prepare one irrelevant result followed by the expected source.
    results = [
        Document(page_content="Other file", metadata={"source_id": "other.txt"}),
        Document(page_content="Expected file", metadata={"source_id": "policy.md"}),
    ]
    # Confirm the relevant source at rank two receives score one half.
    assert reciprocal_rank({"policy.md"}, results) == 0.5

# Check that average precision does not count duplicate chunks as extra sources.
def test_average_precision_deduplicates_source_chunks():
    # Prepare two chunks from the same source followed by another expected source.
    results = [
        Document(page_content="First policy chunk", metadata={"source_id": "policy.md"}),
        Document(page_content="Second policy chunk", metadata={"source_id": "policy.md"}),
        Document(page_content="Shipping chunk", metadata={"source_id": "shipping.txt"}),
    ]
    # Confirm the duplicate policy chunk is not counted as a separate relevant item.
    assert average_precision({"policy.md", "shipping.txt"}, results) == pytest.approx(5 / 6)

