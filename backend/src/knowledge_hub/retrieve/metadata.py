# Import mapping types for the small, explicit metadata filter contract.
from collections.abc import Mapping, Sequence
# Import the shared persistent vector collection.
from knowledge_hub.ingest.vector_store import open_vector_store

# Restrict filters to fields explicitly supported by the application.
ALLOWED_FILTER_FIELDS = {"source_group", "document_type", "effective_date", "department", "access_level"}

# Build a Chroma filter that applies all requested values with logical AND.
def build_metadata_filter(filters: Mapping[str, str] | None) -> dict | None:
    # Return no filter when the caller asks for an unfiltered comparison.
    if not filters:
        return None
    # Start a list of one-field conditions for Chroma's AND operator.
    conditions = []
    # Validate every requested metadata condition before accessing the store.
    for field, value in filters.items():
        # Reject fields that are not in the documented filter contract.
        if field not in ALLOWED_FILTER_FIELDS:
            raise ValueError(f"Unsupported metadata filter field: {field}")
        # Reject empty or non-string values before they reach Chroma.
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Metadata filter '{field}' must be a non-empty string")
        # Add one exact-match condition to the combined filter.
        conditions.append({field: value.strip()})
    # Return one exact-match condition directly when only one was requested.
    if len(conditions) == 1:
        return conditions[0]
    # Ask Chroma to require every condition when two or more are supplied.
    return {"$and": conditions}

# Add the user's allowed groups to metadata relevance filters as an access gate.
def build_access_filter(filters: Mapping[str, str] | None, allowed_groups: Sequence[str] | None) -> dict:
    # Fail closed when the caller did not provide an explicit access scope.
    if not allowed_groups:
        raise PermissionError("No allowed source groups were provided; access is denied")
    # Reject a single string because it would otherwise be treated as characters.
    if isinstance(allowed_groups, str):
        raise PermissionError("Allowed source groups must be a list of group names")
    # Reject malformed scopes rather than silently widening document access.
    if any(not isinstance(group, str) or not group.strip() for group in allowed_groups):
        raise PermissionError("Allowed source groups must be non-empty strings")
    # Build the caller's optional relevance filter using the safe field allowlist.
    relevance_filter = build_metadata_filter(filters)
    # Always add the access condition, even if a relevance filter was supplied.
    access_condition = {"source_group": {"$in": sorted({group.strip() for group in allowed_groups})}}
    # Combine access and relevance conditions so neither can be bypassed.
    if relevance_filter is None:
        return access_condition
    # Flatten combined relevance conditions so Chroma receives simple AND children.
    relevance_conditions = relevance_filter.get("$and", [relevance_filter])
    # Keep access and relevance criteria together under one AND clause.
    return {"$and": [access_condition, *relevance_conditions]}

# Search the collection with optional metadata relevance and authorization filters.
def metadata_search(question: str, limit: int = 5, filters: Mapping[str, str] | None = None, allowed_groups: Sequence[str] | None = None, store=None) -> list:
    # Reject a blank question before making a vector embedding request.
    if not question.strip():
        raise ValueError("Question cannot be empty")
    # Reject invalid result counts early.
    if limit < 1:
        raise ValueError("limit must be at least 1")
    # Keep access checks separate from ordinary relevance filtering.
    if allowed_groups is None:
        # Build only the user-requested relevance filter for an open demo search.
        where_filter = build_metadata_filter(filters)
    else:
        # Require the explicit access scope whenever authorization is requested.
        where_filter = build_access_filter(filters, allowed_groups)
    # Reuse an injected collection for tests or open the configured collection.
    vector_store = store or open_vector_store()
    # Pass the Chroma metadata filter only when the caller selected constraints.
    if where_filter is None:
        return vector_store.similarity_search(question, k=limit)
    # Return source-aware documents that satisfy all supplied filter conditions.
    return vector_store.similarity_search(question, k=limit, filter=where_filter)
