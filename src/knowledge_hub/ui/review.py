import streamlit as st

from knowledge_hub.data.claims_data import get_all_claims
from knowledge_hub.ui.client import post


def _paused_review_fields(graph_result: dict) -> tuple[dict, dict]:
    """Read interrupt data from top-level graph state across LangGraph versions."""
    nested_state = graph_result.get("state", {})
    report = graph_result.get("report", nested_state.get("report"))
    review_request = graph_result.get("review_request", nested_state.get("review_request"))
    if report is None or review_request is None:
        raise ValueError("Paused assessment did not include its report and review request.")
    return report, review_request


def render_review_page(user_id: str) -> None:
    st.header("Review decisions")
    st.write("Review pending claims and record a decision. Each decision is saved to the audit ledger.")

    try:
        claims = get_all_claims()
    except FileNotFoundError:
        st.error("Claims data file is missing.")
        return

    claim_ids = [c["claim_id"] for c in claims]
    claim_id = st.selectbox("Claim to review", claim_ids, index=0)
    if not claim_id:
        st.error("Claim not found.")
        return

    pending = st.session_state.get("pending_review")
    if st.button("Prepare review", type="primary", disabled=bool(pending)):
        try:
            pending = post(f"/claims/{claim_id}/preliminary-assessment", {})
            if not pending.get("paused_for_review"):
                st.error("Claim could not be sent to review.")
                return
            st.session_state["pending_review"] = pending
            st.session_state.pop("last_decision", None)
            st.rerun()
        except RuntimeError as error:
            st.error(str(error))
            return

    if pending:
        if pending["claim_id"] != claim_id:
            st.info(f"Select {pending['claim_id']} to finish the pending review.")
            return
        report, review_request = _paused_review_fields(pending)
        st.divider()
        st.subheader("Preliminary report")
        r1, r2 = st.columns(2)
        r1.write("Claim ID: " + report.get("claim_id", ""))
        r2.write("Recommendation: " + str(report.get("recommendation", "—")).replace("_", " ").title())
        st.write("Coverage result: " + str(report.get("coverage_result", "—")))
        st.write("Summary: " + report.get("summary", "—"))

        estimate = report.get("estimate", {})
        if estimate and estimate.get("ok"):
            st.write("Estimate total: " + estimate.get("currency", "") + " " + str(estimate.get("total", 0)))

        st.write("Citations:")
        for citation in report.get("citations", []):
            st.write("- " + citation.get("document_id", "") + " section " + str(citation.get("section", "")))

        st.write("Evidence on file: " + ", ".join(report.get("evidence_present", [])) or "—")
        st.write("Missing information: " + ", ".join(report.get("missing_information", [])) or "—")

        st.divider()
        st.subheader("Your decision")
        decision = st.selectbox("Decision", ["approve", "override", "request_more_information"],
                                format_func=lambda value: value.replace("_", " ").title())
        with st.form("review_decision_form", border=True):
            reviewer_id = st.text_input("Reviewer ID", value=user_id or "")
            reason = st.text_area("Reason (at least 10 characters)")
            new_recommendation = ""
            missing_items = ""
            if decision == "override":
                new_recommendation = st.text_input("New recommendation")
            if decision == "request_more_information":
                missing_items = st.text_input("Missing items (comma separated)")
            submit = st.form_submit_button("Save decision", type="primary")

        if submit:
            missing_list = [x.strip() for x in missing_items.split(",") if x.strip()]
            review_id = review_request["review_id"]
            try:
                st.session_state["last_decision"] = post(f"/reviews/{review_id}/decision", {
                    "execution_id": pending["execution_id"],
                    "decision": decision,
                    "reviewer_id": reviewer_id.strip(),
                    "reason": reason.strip(),
                    "new_recommendation": new_recommendation.strip() or None,
                    "missing_items": missing_list,
                })
                st.session_state.pop("pending_review")
                st.rerun()
            except RuntimeError as error:
                st.error(str(error))

    last = st.session_state.get("last_decision")
    if last:
        st.divider()
        st.subheader("Decision saved")
        record = last["reviewer_decision"]
        d1, d2 = st.columns(2)
        d1.write("Decision: " + str(record.get("decision", "—")).replace("_", " ").title())
        d2.write("Reviewer: " + record.get("reviewer_id", "—"))
        st.write("Status: " + record.get("new_status", "—"))
        st.write("Reason: " + record.get("reason", "—"))
        if record.get("new_recommendation"):
            st.write("New recommendation: " + record["new_recommendation"])
        if record.get("missing_items"):
            st.write("Missing items: " + ", ".join(record["missing_items"]))

        with st.expander("Audit trail"):
            audit = last["audit"]
            decisions = audit.get("decisions", []) if audit.get("ok") else []
            if decisions:
                for event in decisions:
                    st.write(event.get("created_at", "") + " | " + event.get("decision", "") + " | " + event.get("reviewer_id", "") + " | " + event.get("new_status", "") + " | " + event.get("reason", ""))
            else:
                st.write("No audit events recorded.")
