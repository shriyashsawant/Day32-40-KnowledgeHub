import pytest

from knowledge_hub.retrieve.metadata import permitted_access_levels, permitted_source_types


@pytest.mark.parametrize("role, levels", [
    ("customer", ("shared",)),
    ("claims_officer", ("shared", "claims_officer")),
    ("claims_reviewer", ("shared", "claims_officer", "claims_reviewer")),
])
def test_document_access_by_role(role, levels):
    assert permitted_access_levels(role) == levels
    expected = ["historical_claim"] if role == "claims_reviewer" else []
    assert permitted_source_types("claim", role, 1, ["historical_claim"]) == expected


def test_unknown_role_cannot_search():
    with pytest.raises(PermissionError):
        permitted_access_levels("auditor")
    with pytest.raises(PermissionError):
        permitted_source_types("claim", "auditor", 1, None)
