from knowledge_hub.config.settings import ROLE_ACCESS_LEVELS


def permitted_source_types(query, role, top_k, source_types):
    """Apply the same visibility rules before indexed and offline search."""
    if role not in ROLE_ACCESS_LEVELS:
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
