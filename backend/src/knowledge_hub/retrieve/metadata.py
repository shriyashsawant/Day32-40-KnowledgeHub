"""Document visibility and Chroma filters."""

from collections.abc import Mapping, Sequence

from knowledge_hub.ingest.vector_store import open_vector_store
from knowledge_hub.retrieve.hybrid_search import similarity_search

ALLOWED_FILTER_FIELDS = {"source_group", "document_type", "effective_date", "department", "access_level"}
ROLE_ACCESS_LEVELS = {
    "customer": ("shared",),
    "claims_officer": ("shared", "claims_officer"),
    "claims_reviewer": ("shared", "claims_officer", "claims_reviewer"),
}


def permitted_source_types(query, role, top_k, source_types):
    """Apply the same visibility rules before indexed and offline search."""
    if role not in {"customer", "claims_officer", "claims_reviewer"}:
        raise PermissionError("role is not authorized for the synthetic corpus")
    if not query.strip() or not 1 <= top_k <= 10:
        raise ValueError("query must be non-empty and top_k must be between 1 and 10")
    role_types = (
        ["policy", "sop", "historical_claim"] if role == "claims_reviewer" else ["policy", "sop"]
    )
    if source_types is not None and not set(source_types).issubset(
        {"policy", "sop", "historical_claim"}
    ):
        raise ValueError("source_types contains an unsupported value")
    return [kind for kind in role_types if source_types is None or kind in source_types]


def permitted_access_levels(role: str) -> tuple[str, ...]:
    """Return document ACL values granted to the authenticated role."""
    try:
        return ROLE_ACCESS_LEVELS[role]
    except KeyError as error:
        raise PermissionError("role is not authorized for the synthetic corpus") from error


def _conditions(filters):
    """Validate each field once before building a Chroma query."""
    conditions = []
    for field, value in (filters or {}).items():
        if field not in ALLOWED_FILTER_FIELDS:
            raise ValueError(f"Unsupported metadata filter field: {field}")
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Metadata filter '{field}' must be a non-empty string")
        conditions.append({field: value.strip()})
    return conditions


def build_metadata_filter(filters: Mapping[str, str] | None) -> dict | None:
    """Combine optional exact matches for the standalone document search."""
    conditions = _conditions(filters)
    if not conditions:
        return None
    return conditions[0] if len(conditions) == 1 else {"$and": conditions}


def build_access_filter(filters: Mapping[str, str] | None, allowed_groups: Sequence[str] | None) -> dict:
    """Require a valid group scope even when no other filters are set."""
    if not allowed_groups:
        raise PermissionError("No allowed source groups were provided; access is denied")
    if isinstance(allowed_groups, str):
        raise PermissionError("Allowed source groups must be a list of group names")
    if any(not isinstance(group, str) or not group.strip() for group in allowed_groups):
        raise PermissionError("Allowed source groups must be non-empty strings")
    groups = sorted({group.strip() for group in allowed_groups})
    access = {"source_group": {"$in": groups}}
    conditions = _conditions(filters)
    return {"$and": [access, *conditions]} if conditions else access


def metadata_search(
    question: str,
    limit: int = 5,
    filters: Mapping[str, str] | None = None,
    allowed_groups: Sequence[str] | None = None,
    store=None,
) -> list:
    """Apply the access scope whenever the caller supplies one."""
    if not question.strip():
        raise ValueError("Question cannot be empty")
    if limit < 1:
        raise ValueError("limit must be at least 1")
    if allowed_groups is None:
        where_filter = build_metadata_filter(filters)
    else:
        where_filter = build_access_filter(filters, allowed_groups)
    vector_store = store or open_vector_store()
    return similarity_search(vector_store, question, limit, where_filter)
