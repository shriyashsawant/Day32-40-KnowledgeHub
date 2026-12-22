import streamlit as st
from frontend.ui.timeline import show_timeline
from frontend.ui.estimate import show_estimate

from frontend.ui import client
from frontend.ui.client import send_for_assessment


def render_claims_page() -> None:
    """Show registered claims and let officers request assessment."""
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
        intake = record.get("intake") or {}
        st.subheader("Intake decision")
        st.write("Status: " + str(intake.get("status", "registered")).replace("_", " ").title())
        st.write("Officer note: " + (intake.get("officer_note") or "No officer note was recorded."))
    else:
        st.caption("Preloaded example claim · No customer request")
    review_id = record.get("pending_review_id")
    latest = record.get("latest_status")
    label = "Start a new assessment" if latest else "Send for preliminary assessment"
    if review_id:
        st.info(f"{claim_id} is awaiting reviewer decision (review #{review_id}).")
    elif latest:
        st.info(
            "Previous review outcome · " + latest.replace("_", " ").capitalize()
            + ". A new assessment creates a separate review; it does not re-open the old decision."
        )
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

    reviews = record.get("review_history", [])
    if reviews:
        st.divider()
        st.subheader("Assessment and review history")
        for review in reviews:
            request = review.get("request", {})
            decisions = review.get("decisions", [])
            with st.expander(f"Review #{review['review_id']} · {review['created_at']}"):
                st.write("Recommendation: " + str(request.get("recommendation", "—")).replace("_", " ").title())
                report = request.get("report")
                if report:
                    if report.get("suggested_action"):
                        st.write("Suggested action · " + report["suggested_action"])
                    st.write("Assessment: " + report.get("summary", "No summary."))
                    st.write("Coverage: " + report.get("coverage_result", "Unavailable"))
                    st.write("Missing information: " + ", ".join(report.get("missing_information", [])))
                    report_estimate = report.get("estimate", {})
                    if report_estimate.get("ok"):
                        show_estimate(report_estimate)
                    citations = report.get("citations", [])
                    if citations:
                        st.write("Cited pages: " + ", ".join(
                            f"{item['document_id']} page {item['section']}" for item in citations
                        ))
                    advisory = report.get("policy_assessment") or {}
                    if advisory:
                        st.write("Policy text check: " + advisory.get("status", "unknown"))
                        if advisory.get("explanation"):
                            st.write(advisory["explanation"])
                else:
                    st.caption("Full report details were not saved for this older review.")
                if decisions:
                    for decision in decisions:
                        st.markdown("---")
                        st.write("Decision: " + decision.get("decision", "").replace("_", " ").title())
                        st.write("Reviewer: " + decision.get("reviewer_id", "—"))
                        st.write("Reason: " + decision.get("reason", "—"))
                        st.write("Status: " + decision.get("new_status", "—").replace("_", " ").title())
                else:
                    st.info("No reviewer decision has been recorded yet.")
