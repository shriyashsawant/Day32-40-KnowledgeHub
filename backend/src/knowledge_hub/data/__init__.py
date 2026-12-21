# Data access layer: structured claims data and customer intake.
from knowledge_hub.data.claim_and_policy_records import (
    DATA_ROOT, get_all_claims, get_claim, get_claim_scenario, get_policy,
    initialize_data, load_json,
)
from knowledge_hub.data.claim_intake import (
    EVIDENCE_OPTIONS,
    list_submissions,
    register_submission,
    submit_claim,
    update_submission_status,
)

__all__ = [
    "DATA_ROOT",
    "EVIDENCE_OPTIONS",
    "get_all_claims",
    "get_claim",
    "get_claim_scenario",
    "get_policy",
    "list_submissions",
    "load_json",
    "register_submission",
    "submit_claim",
    "update_submission_status",
]

# All entry points share the same claims table.
initialize_data()
