# Import pytest for checking rejected filters and denied access.
import pytest
# Import the metadata filter and access-scope helpers.
from knowledge_hub.retrieve.document_filters import build_access_filter, build_metadata_filter, metadata_search

# Store the last Chroma-style filter while returning one fake source record.
class FakeVectorStore:
    # Initialize the fake with no prior search filter.
    def __init__(self):
        # Keep the most recent filter for assertions.
        self.last_filter = None
    # Return an empty result for an unfiltered search or a predictable item otherwise.
    def similarity_search(self, question, k, filter=None):
        # Save the where filter passed by the metadata retrieval function.
        self.last_filter = filter
        # Return no results because this test is about the filter contract.
        return []

# Check that multiple metadata constraints are combined with logical AND.
def test_build_metadata_filter_uses_and_for_two_constraints():
    # Build an exact-match filter for source group and document type.
    result = build_metadata_filter({"source_group": "hr", "document_type": "employee_policy"})
    # Confirm both conditions must be true for a match.
    assert result == {"$and": [{"source_group": "hr"}, {"document_type": "employee_policy"}]}

# Check that unsupported metadata keys fail before searching.
def test_invalid_metadata_key_is_rejected():
    # Confirm an unknown metadata field cannot widen or alter a search.
    with pytest.raises(ValueError, match="Unsupported metadata filter field"):
        build_metadata_filter({"password": "secret"})

# Check that access filters always include an explicit group constraint.
def test_access_filter_keeps_access_and_relevance_conditions_together():
    # Combine an HR access scope with two user relevance filters.
    result = build_access_filter({"source_group": "hr", "document_type": "employee_policy"}, ["hr", "claims"])
    # Confirm the required source-group authorization condition is present.
    assert result["$and"][0] == {"source_group": {"$in": ["claims", "hr"]}}
    # Confirm the user relevance conditions are still enforced.
    assert {"document_type": "employee_policy"} in result["$and"]

# Check that a missing access scope fails closed instead of searching broadly.
def test_missing_allowed_groups_denies_access():
    # Confirm no omitted or empty access list is interpreted as public access.
    with pytest.raises(PermissionError, match="access is denied"):
        build_access_filter(None, [])

# Check that a malformed string cannot be interpreted as a group list.
def test_malformed_allowed_groups_denies_access():
    # Confirm a single string is not expanded into individual character groups.
    with pytest.raises(PermissionError, match="list of group names"):
        build_access_filter(None, "hr")

# Check that the metadata search forwards its AND filter to the vector store.
def test_metadata_search_passes_constraints_to_chroma():
    # Create a fake store so the test performs no network request.
    store = FakeVectorStore()
    # Run a constrained query with an explicit allowed group.
    metadata_search("remote work", filters={"source_group": "hr", "document_type": "employee_policy"}, allowed_groups=["hr"], store=store)
    # Confirm the access requirement and relevance conditions were all forwarded.
    assert store.last_filter["$and"][0] == {"source_group": {"$in": ["hr"]}}
    # Confirm the second metadata field remains a required condition.
    assert {"document_type": "employee_policy"} in store.last_filter["$and"]
