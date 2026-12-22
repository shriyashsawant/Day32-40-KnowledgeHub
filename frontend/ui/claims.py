import streamlit as st
from frontend.ui.timeline import show_timeline
from frontend.ui.estimate import show_estimate

from frontend.ui import client
from frontend.ui.client import send_for_assessment


def render_claims_page() -> None:
    st.header("Claim records")
    st.write("Use a CLM- number to check coverage and repair costs. Requests awaiting registration are under Pending requests.")

    try:
        claims = client.get("/claims/records").get("claims", [])
    except RuntimeError as error:
        st.error(str(error))
        return
    if not claims:
        st.info("No claims have been registered.")
        return

    claim_ids = [c["claim_id"] for c in claims]
    recent = st.session_state.pop("recent_claim_id", None)
    if recent in claim_ids:
        st.session_state["record_claim_id"] = recent
    claim_id = st.selectbox("Select a claim", claim_ids, key="record_claim_id")
    claim = next((c for c in claims if c["claim_id"] == claim_id), None)

    if not claim:
        st.error("Claim not found.")
        return
    try:
        record = client.get(f"/claims/{claim_id}/record")
    except RuntimeError as error:
        st.error(str(error))
        return

    if claim.get("submission_id") is not None:
        st.caption(f"Original request SUB-{claim['submission_id']:05d} → Claim {claim_id}")
    else:
        st.caption("Preloaded example claim · No customer request")
    review_id = record.get("pending_review_id")
    latest = record.get("latest_status")
    label = "Start a new assessment" if latest else "Send for preliminary assessment"
    if review_id:
        st.info(f"{claim_id} is awaiting reviewer decision (review #{review_id}).")
    elif latest:
        st.info("Previous review outcome · " + latest.replace("_", " ").capitalize())
    elif claim["claim_status"] in {"under_review", "pending_review"}:
        st.caption("The sample status predates this workflow. No review has been sent here yet.")
    previous = show_timeline(claim_id)
    confirmed = True
    if latest and not review_id:
        confirmed = st.checkbox(f"Create a new review after #{previous} and retain the previous decision",
                                key=f"confirm_{claim_id}_{previous}")
    if not review_id and st.button(label, type="primary", key=f"assess_{claim_id}", disabled=not confirmed):
        try:
            with st.spinner("Running the three assessment checks…", show_time=True):
                send_for_assessment(claim_id, previous)
            st.rerun()
        except RuntimeError as error:
            st.error(str(error))

    st.subheader("Claim details")
    status = latest or claim["claim_status"]
    c1, c2, c3 = st.columns(3)
    c1.metric("Claim", claim_id)
    c2.metric("Policy", claim["policy_number"])
    c3.metric("Incident date", claim["incident_date"])
    st.write(claim["reported_description"])
    st.caption("  ·  ".join(value.replace("_", " ").capitalize() for value in
                           [claim["vehicle_type"], claim["damage_type"], claim.get("severity") or "Severity missing", status]))
    for label, key in [("On file", "evidence_present"), ("Missing", "evidence_missing")]:
        items = [item.replace("_", " ") for item in claim.get(key, [])]
        st.write(label + " · " + (", ".join(items) or "None"))

    st.divider()
    st.subheader("Coverage check")
    coverage_result = record["coverage"]
    v1, v2 = st.columns(2)
    v1.write("Coverage result: " + str(coverage_result.get("coverage_result", "unknown")))
    rule_ids = coverage_result.get("rule_ids", [])
    v2.write("Rule applied: " + (rule_ids[0] if rule_ids else "none"))
    st.write("Reason: " + coverage_result.get("reason", "No reason recorded."))

    st.divider()
    st.subheader("Repair estimate")
    estimate = record["estimate"]
    if estimate.get("ok"):
        show_estimate(estimate)
    else:
        st.warning("Estimate could not be calculated: " + estimate.get("message", "unknown error"))
