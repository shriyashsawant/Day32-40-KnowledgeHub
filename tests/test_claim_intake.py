"""Tests for customer claim intake and officer registration."""

import pytest
from langgraph.checkpoint.memory import MemorySaver

from knowledge_hub.claims.assessment_graph import build_assessment_graph
from knowledge_hub.data import claim_intake
from knowledge_hub.data.claims_data import get_all_claims, get_claim


def _submit_sample():
    return claim_intake.submit_claim(
        policy_number="POLICY-5004",
        incident_date="2026-10-18",
        vehicle_type="hatchback",
        damage_type="front_bumper",
        severity="moderate",
        description="Front bumper damaged in a low-speed parking collision.",
        claimed_amount=28000,
        evidence_present=["policy_schedule", "damage_photos"],
    )


def test_customer_submission_is_held_until_officer_registers():

    submission = _submit_sample()

    assert submission["status"] == "submitted"
    assert submission["claim_id"] is None
    assert submission["evidence_missing"] == []
    assert claim_intake.list_submissions("submitted")[0]["id"] == submission["id"]

    registered = claim_intake.register_submission(
        submission["id"], "Policy and submitted details checked."
    )
    assert registered["claim_id"] == "CLM-1011"
    assert registered["record_source"] == "registered_claims"
    assert get_claim("CLM-1011") == registered
    assert any(item["claim_id"] == "CLM-1011" for item in get_all_claims())
    assert claim_intake.list_submissions("submitted") == []


def test_customer_records_and_policies_are_scoped_by_selected_user():
    from knowledge_hub.chat.chat_tools import _claim_lookup, _policy_lookup

    first = _submit_sample()
    own_claim = claim_intake.register_submission(
        first["id"],
        "Policy and submitted details checked.",
    )
    second = claim_intake.submit_claim(
        policy_number="POLICY-5010",
        incident_date="2026-12-01",
        vehicle_type="sedan",
        damage_type="rear_door",
        severity="minor",
        description="Rear door damaged in a parking lot collision.",
        claimed_amount=18000,
        evidence_present=["policy_schedule", "damage_photos"],
        customer_id="customer-1002",
    )
    other_claim = claim_intake.register_submission(second["id"], "Policy and submitted details checked.")

    assert get_claim(own_claim["claim_id"], "customer-1001") == own_claim
    assert get_claim(other_claim["claim_id"], "customer-1001") is None
    assert _claim_lookup(claim_id=other_claim["claim_id"], customer_id="customer-1001") == {
        "ok": False,
        "claims": [],
    }
    own_claims = _claim_lookup(customer_id="customer-1001", list_all=True)
    assert own_claim["claim_id"] in {claim["claim_id"] for claim in own_claims["claims"]}
    assert other_claim["claim_id"] not in {claim["claim_id"] for claim in own_claims["claims"]}
    assert _policy_lookup("POLICY-5010", "customer-1001")["ok"] is False
    assert _policy_lookup("POLICY-5010", "customer-1002")["ok"] is True


def test_claim_intake_rejects_policy_or_vehicle_not_linked_to_customer():
    with pytest.raises(ValueError, match="not linked"):
        claim_intake.submit_claim(
            "POLICY-5010", "2026-12-01", "sedan", "rear_door", "minor",
            "Rear door damaged in a parking lot collision.", 18000,
            ["policy_schedule", "damage_photos"], customer_id="customer-1001",
        )

    with pytest.raises(ValueError, match="Vehicle type does not match"):
        claim_intake.submit_claim(
            "POLICY-5004", "2026-12-01", "SUV", "rear_door", "minor",
            "Rear door damaged in a parking lot collision.", 18000,
            ["policy_schedule", "damage_photos"], customer_id="customer-1001",
        )


def test_submission_flags_evidence_and_officer_can_hold_for_follow_up():
    submission = claim_intake.submit_claim(
        policy_number="POLICY-5010",
        incident_date="2026-12-01",
        vehicle_type="sedan",
        damage_type="fire_damage",
        severity="major",
        description="Fire damage reported in the engine compartment.",
        claimed_amount=60000,
        evidence_present=[],
        customer_id="customer-1002",
    )

    assert set(submission["evidence_missing"]) == {
        "policy_schedule",
        "damage_photos",
        "fire_authority_report",
        "inspection_findings",
    }
    with pytest.raises(ValueError, match="Cannot register yet"):
        claim_intake.register_submission(submission["id"], "Officer checked policy.")
    assert claim_intake.list_submissions("submitted")[0]["status"] == "submitted"
    held = claim_intake.update_submission_status(
        submission["id"], "needs_information", "Please provide the fire report."
    )
    assert held["status"] == "needs_information"
    with pytest.raises(ValueError, match="no longer waiting"):
        claim_intake.register_submission(submission["id"], "Checked by officer.")


def test_customer_description_must_have_basic_detail():
    with pytest.raises(ValueError, match="three words"):
        claim_intake.submit_claim(
            policy_number="POLICY-5004",
            incident_date="2026-12-01",
            vehicle_type="hatchback",
            damage_type="side_mirror",
            severity="minor",
            description="bxgngfxngfnfxgx",
            claimed_amount=25000,
            evidence_present=["policy_schedule", "damage_photos"],
        )


def test_customer_can_update_a_request_returned_for_information():
    submission = claim_intake.submit_claim(
        policy_number="POLICY-5010",
        incident_date="2026-12-01",
        vehicle_type="sedan",
        damage_type="fire_damage",
        severity="major",
        description="Fire damage reported in the engine compartment.",
        claimed_amount=60000,
        evidence_present=[],
        customer_id="customer-1002",
    )
    claim_intake.update_submission_status(
        submission["id"], "needs_information", "Please provide the fire report."
    )

    updated = claim_intake.submit_claim(
        policy_number="POLICY-5010",
        incident_date="2026-12-01",
        vehicle_type="sedan",
        damage_type="fire_damage",
        severity="major",
        description="Fire damage reported in the engine compartment.",
        claimed_amount=60000,
        evidence_present=["policy_schedule", "damage_photos", "fire_authority_report"],
        submission_id=submission["id"],
        customer_id="customer-1002",
    )

    assert updated["id"] == submission["id"]
    assert updated["status"] == "submitted"
    assert updated["evidence_missing"] == ["inspection_findings"]


def test_registered_customer_claim_can_enter_existing_assessment_graph():
    submission = _submit_sample()
    claim = claim_intake.register_submission(submission["id"], "Policy and submitted details checked.")

    graph = build_assessment_graph(checkpointer=MemorySaver())
    result = graph.invoke(
        {"claim_id": claim["claim_id"], "execution_id": "new-claim-test"},
        {"configurable": {"thread_id": "new-claim-test"}},
    )

    assert result["__interrupt__"]
    assert result["report"]["claim_id"] == claim["claim_id"]
    assert result["report"]["coverage_result"] == "needs_review"


@pytest.mark.parametrize("damage, expected", [
    ("front_bumper", []),
    ("theft", ["keys_information", "police_report"]),
    ("fire_damage", ["fire_authority_report", "inspection_findings"]),
])
def test_evidence_rules_without_database(damage, expected):
    from knowledge_hub.data.intake_rules import check_evidence

    present, missing = check_evidence(damage, ["policy_schedule", "damage_photos"])
    assert present == ["incident_description", "damage_photos", "policy_schedule"]
    assert missing == expected


def test_registered_claim_maps_directly_to_customer_tool(monkeypatch):
    from knowledge_hub.chat import chat_tools as tools

    request = _submit_sample()
    claim = claim_intake.register_submission(request["id"], "Checked the supplied evidence")
    lookup = next(tool for tool in tools.build_tools("customer", "customer-1001")
                  if tool.name == "lookup_claims")

    def unexpected_list(*args):
        pytest.fail("Looking up one claim should not load all customer claims")

    monkeypatch.setattr(tools, "get_all_claims", unexpected_list)
    result = lookup.invoke({"claim_id": claim["claim_id"].lower()})
    assert result["claims"] == [claim]
    assert claim["submission_id"] == request["id"]
    assert claim["reported_description"] == request["description"]
    assert "officer_note" not in claim
    assert lookup.invoke({"claim_id": claim["claim_id"], "damage_type": "theft"})["claims"] == []


def test_request_requires_a_known_customer():
    with pytest.raises(ValueError, match="Select a demo customer"):
        claim_intake.submit_claim(
            "POLICY-5004", "2026-10-18", "hatchback", "front_bumper", "moderate",
            "The bumper was damaged outside the house.", 28000,
            ["policy_schedule", "damage_photos"], customer_id="unassigned",
        )
    assert claim_intake.list_submissions() == []
