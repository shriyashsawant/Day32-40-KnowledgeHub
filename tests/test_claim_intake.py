"""Tests for customer claim intake and officer registration."""

import pytest
from langgraph.checkpoint.memory import MemorySaver

from knowledge_hub.data import claim_intake
from knowledge_hub.retrieve import reliability
from knowledge_hub.claims.assessment import build_assessment_graph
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


def test_customer_submission_is_held_until_officer_registers(tmp_path, monkeypatch):
    monkeypatch.setattr(claim_intake, "INTAKE_DB", tmp_path / "intake.sqlite")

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


def test_customer_records_and_policies_are_scoped_by_selected_user(tmp_path, monkeypatch):
    from knowledge_hub.api.chat import _claim_lookup, _policy_lookup

    monkeypatch.setattr(claim_intake, "INTAKE_DB", tmp_path / "intake.sqlite")
    first = _submit_sample()
    own_claim = claim_intake.register_submission(
        first["id"], "Policy and submitted details checked.",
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
    other_claim = claim_intake.register_submission(
        second["id"], "Policy and submitted details checked."
    )

    assert claim_intake.get_registered_claim(
        own_claim["claim_id"], "customer-1001"
    ) == own_claim
    assert claim_intake.get_registered_claim(
        other_claim["claim_id"], "customer-1001"
    ) is None
    assert _claim_lookup(claim_id=other_claim["claim_id"], customer_id="customer-1001") == {
        "ok": False, "claims": []
    }
    own_claims = _claim_lookup(customer_id="customer-1001", list_all=True)
    assert own_claim["claim_id"] in {
        claim["claim_id"] for claim in own_claims["claims"]
    }
    assert other_claim["claim_id"] not in {
        claim["claim_id"] for claim in own_claims["claims"]
    }
    assert _policy_lookup("POLICY-5010", "customer-1001")["ok"] is False
    assert _policy_lookup("POLICY-5010", "customer-1002")["ok"] is True


def test_submission_flags_evidence_and_officer_can_hold_for_follow_up(tmp_path, monkeypatch):
    monkeypatch.setattr(claim_intake, "INTAKE_DB", tmp_path / "intake.sqlite")
    submission = claim_intake.submit_claim(
        policy_number="POLICY-5010",
        incident_date="2026-12-01",
        vehicle_type="sedan",
        damage_type="fire_damage",
        severity="major",
        description="Fire damage reported in the engine compartment.",
        claimed_amount=60000,
        evidence_present=[],
    )

    assert set(submission["evidence_missing"]) == {
        "policy_schedule", "damage_photos", "fire_authority_report", "inspection_findings"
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


def test_customer_description_must_have_basic_detail(tmp_path, monkeypatch):
    monkeypatch.setattr(claim_intake, "INTAKE_DB", tmp_path / "intake.sqlite")
    with pytest.raises(ValueError, match="three words"):
        claim_intake.submit_claim(
            policy_number="POLICY-5004",
            incident_date="2026-12-01",
            vehicle_type="SUV",
            damage_type="side_mirror",
            severity="minor",
            description="bxgngfxngfnfxgx",
            claimed_amount=25000,
            evidence_present=["policy_schedule", "damage_photos"],
        )


def test_customer_can_update_a_request_returned_for_information(tmp_path, monkeypatch):
    monkeypatch.setattr(claim_intake, "INTAKE_DB", tmp_path / "intake.sqlite")
    submission = claim_intake.submit_claim(
        policy_number="POLICY-5010",
        incident_date="2026-12-01",
        vehicle_type="sedan",
        damage_type="fire_damage",
        severity="major",
        description="Fire damage reported in the engine compartment.",
        claimed_amount=60000,
        evidence_present=[],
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
    )

    assert updated["id"] == submission["id"]
    assert updated["status"] == "submitted"
    assert updated["evidence_missing"] == ["inspection_findings"]


def test_registered_customer_claim_can_enter_existing_assessment_graph(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(claim_intake, "INTAKE_DB", tmp_path / "intake.sqlite")
    monkeypatch.setattr(reliability, "REVIEW_DB", tmp_path / "reviews.sqlite")
    submission = _submit_sample()
    claim = claim_intake.register_submission(
        submission["id"], "Policy and submitted details checked."
    )

    graph = build_assessment_graph(checkpointer=MemorySaver())
    result = graph.invoke(
        {"claim_id": claim["claim_id"], "execution_id": "new-claim-test"},
        {"configurable": {"thread_id": "new-claim-test"}},
    )

    assert result["__interrupt__"]
    assert result["report"]["claim_id"] == claim["claim_id"]
    assert result["report"]["coverage_result"] == "needs_review"
