"""Read the repository's explicitly fictional KnowledgeHub claims sample data."""

# Import JSON support for the small local structured records.
import json
# Import paths so data is found relative to this project, not the shell directory.
from pathlib import Path
# Import basic types for simple, readable return annotations.
from typing import Any

# Resolve the project root from this module's stable src/package location.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
# Point to the extracted cleaned synthetic package from the source repository.
DATA_ROOT = PROJECT_ROOT / "data" / "KnowledgeHub_Synthetic_Data_Pack"


# Read one local JSON file from the synthetic pack without network access.
def load_json(relative_path: str) -> Any:
    # Join only a package-relative path and read it as UTF-8 text.
    path = DATA_ROOT / relative_path
    # Fail with an actionable message if the project data folder was moved.
    if not path.is_file():
        raise FileNotFoundError(f"Synthetic data file is missing: {path}")
    # Parse and return the JSON value stored in that local file.
    return json.loads(path.read_text(encoding="utf-8"))


# Return the claim row matching one stable sample claim ID.
def get_claim(claim_id: str) -> dict[str, Any] | None:
    # Load the small public fictional claim list from the repository pack.
    claims = load_json("structured_data/claims.json")
    # Return only the row requested by the caller.
    claim = next((claim for claim in claims if claim["claim_id"] == claim_id), None)
    if claim is not None:
        return claim
    # Officer-registered customer claims live in SQLite, never in the seed JSON.
    from knowledge_hub.data.claim_intake import get_registered_claim

    return get_registered_claim(claim_id)


def get_all_claims() -> list[dict[str, Any]]:
    """Return seeded sample claims plus claims registered through customer intake."""
    claims = load_json("structured_data/claims.json")
    from knowledge_hub.data.claim_intake import list_registered_claims

    return [*claims, *list_registered_claims()]


# Return the policy record matching one stable sample policy number.
def get_policy(policy_number: str) -> dict[str, Any] | None:
    # Load structured policy dates and types from the synthetic package.
    policies = load_json("structured_data/policies.json")
    # Return only the matching policy row.
    return next((policy for policy in policies if policy["policy_number"] == policy_number), None)


# Return a sample orchestration scenario for a selected claim.
def get_claim_scenario(claim_id: str) -> dict[str, Any] | None:
    # Load the project's deterministic agent scenario list.
    scenarios = load_json("agent_scenarios/claim_workflow_scenarios.json")
    # Find the scenario that references the selected synthetic claim.
    return next((scenario for scenario in scenarios if scenario["claim_id"] == claim_id), None)
