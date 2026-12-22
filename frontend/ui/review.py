import streamlit as st
from frontend.ui.timeline import show_timeline
from frontend.ui.estimate import show_estimate

from frontend.ui import client
from frontend.ui.client import post


def _paused_review_fields(graph_result: dict) -> tuple[dict, dict]:
    """Read interrupt data from top-level graph state across LangGraph versions."""
    nested_state = graph_result.get("state", {})
    report = graph_result.get("report", nested_state.get("report"))
    review_request = graph_result.get("review_request", nested_state.get("review_request"))
    if report is None or review_request is None:
        raise ValueError("Paused assessment did not include its report and review request.")
    return report, review_request


def render_review_page(user_id: str) -> None:
    """Open a queued assessment and record the reviewer's decision."""
    st.header("Review decisions")
    st.write("Review pending claims and record a decision. Each decision is saved to the audit ledger.")

    saved = st.session_state.pop("decision_notice", None)
    if saved:
        st.success(f"Decision saved for {saved}. Open History to see the audit trail.")

    try:
        queue = client.get("/reviews/pending").get("reviews", {})
    except RuntimeError as error:
        st.error(str(error))
        return
    if not queue:
        st.session_state.pop("pending_review", None)
        st.info("No claims are awaiting a decision. Claims appear here after preliminary assessment.")
        return

    claim_ids = sorted(queue, key=queue.get, reverse=True)
    if st.session_state.get("review_claim_id") not in queue:
        st.session_state.pop("review_claim_id", None)
    claim_id = st.selectbox("Claim to review", claim_ids, key="review_claim_id")
    pending = st.session_state.get("pending_review")
    if pending and (pending["claim_id"] != claim_id or
                    queue.get(claim_id) != pending["review_request"]["review_id"]):
        st.session_state.pop("pending_review")
        pending = None

    label = "Refresh pending review" if pending else "Open pending review"
    if st.button(label, type="primary" if not pending else "secondary"):
        try:
            payload = {"pending_review_id": queue[claim_id], "retry_policy_advisory": True}
            with st.spinner("Loading assessment and evidence…", show_time=True):
                pending = post(f"/claims/{claim_id}/preliminary-assessment", payload)
            if not pending.get("paused_for_review"):
                st.error("Claim could not be sent to review.")
                return
            st.session_state["pending_review"] = pending
            st.rerun()
        except RuntimeError as error:
            st.error(str(error))
            return

    if pending:
        report, review_request = _paused_review_fields(pending)
        st.divider()
        st.subheader("Preliminary report")
        st.write("**" + claim_id + "** · " + report.get("summary", "No description supplied."))
        policy_assessment = report.get("policy_assessment") or {}
        if report.get("suggested_action"):
            needs_check = (
                policy_assessment.get("status") == "completed"
                and policy_assessment.get("match") in {"conflict", "unclear"}
            )
            show_action = st.warning if needs_check else st.info
            show_action("**Suggested action**\n\n" + report["suggested_action"])
        st.caption("The workflow suggests the next step. Only a reviewer can approve progression.")
        show_timeline(claim_id)
        if report.get("issues"):
            st.warning("Incomplete assessment. Review the missing or unavailable checks before deciding.")
            for name, message in report["issues"].items():
                st.write(f"{name.replace('_', ' ').title()}: {message}")
        if report.get("attempts"):
            counts = [f"{name} {count}" for name, count in report["attempts"].items()]
            st.caption("Check attempts: " + " · ".join(counts))
        route = str(report.get("recommendation", "—")).replace("_", " ").capitalize()
        coverage = str(report.get("coverage_result", "—")).replace("_", " ").capitalize()
        st.write(f"**Workflow recommendation** · {route}")
        st.write(f"**Coverage result** · {coverage}")
        if report.get("coverage_reason"):
            st.write(report["coverage_reason"])
        if report.get("policy_rule_ids"):
            st.caption("Applied rules · " + ", ".join(report["policy_rule_ids"]))
        if policy_assessment:
            st.subheader("Policy wording check (AI advisory)")
            if report.get("advisory_refreshed"):
                st.caption("Rechecked for this session. The original report remains in the audit history.")
            if policy_assessment.get("status") == "completed":
                match = policy_assessment.get("match", "unclear").replace("_", " ").title()
                st.write(f"Description alignment: {match}")
                st.write(policy_assessment.get("explanation", "No explanation returned."))
                pages = policy_assessment.get("sources", [])
                if pages:
                    st.caption("Compared pages: " + ", ".join(
                        f"{page['document_id']} page {page['section']}" for page in pages
                    ))
                    st.caption("These are the pages Gemini received. Verify its explanation against the policy.")
                if policy_assessment.get("supporting_details"):
                    st.write("Supporting details: " + "; ".join(policy_assessment["supporting_details"]))
                if policy_assessment.get("missing_or_conflicting_details"):
                    st.write("Needs reviewer attention: " + "; ".join(
                        policy_assessment["missing_or_conflicting_details"]
                    ))
            else:
                st.warning(policy_assessment.get("message", "Policy text comparison not available."))
                if policy_assessment.get("status") == "unavailable":
                    st.caption("Use Refresh pending review to retry the wording check.")

        estimate = report.get("estimate", {})
        if estimate and estimate.get("ok"):
            st.subheader("Repair estimate")
            show_estimate(estimate)

        st.write("Citations:")
        for citation in report.get("citations", []):
            st.write("- " + citation.get("document_id", "") + " section " + str(citation.get("section", "")))

        present = [item.replace("_", " ") for item in report.get("evidence_present") or []]
        missing = report.get("missing_information") or []
        required = [item.replace("_", " ") for item in missing if item != "police_report_if_required"]
        st.write("Evidence on file · " + (", ".join(present) or "None"))
        st.write("Missing information · " + (", ".join(required) or "None confirmed"))
        if "police_report_if_required" in missing:
            st.write("Conditional evidence · Police report, only if required")

        st.divider()
        st.subheader("Your decision")
        decision = st.selectbox("Decision", ["approve", "override", "request_more_information"],
                                index=None, placeholder="Choose a decision",
                                key=f"decision_{review_request['review_id']}",
                                format_func=lambda value: value.replace("_", " ").title())
        with st.form(f"review_decision_{review_request['review_id']}", border=True):
            st.caption(f"Decision recorded as {user_id}")
            reason = st.text_area("Reason (at least 10 characters)")
            new_recommendation = ""
            missing_items = ""
            if decision == "override":
                new_recommendation = st.text_input("New recommendation")
            if decision == "request_more_information":
                missing_items = st.text_input("Missing items (comma separated)")
            submit = st.form_submit_button("Save decision", type="primary", disabled=decision is None)

        if submit:
            missing_list = [x.strip() for x in missing_items.split(",") if x.strip()]
            review_id = review_request["review_id"]
            try:
                post(f"/reviews/{review_id}/decision", {
                    "execution_id": pending["execution_id"],
                    "decision": decision,
                    "reason": reason.strip(),
                    "new_recommendation": new_recommendation.strip() or None,
                    "missing_items": missing_list,
                })
                st.session_state["decision_notice"] = claim_id
                st.session_state.pop("pending_review")
                st.rerun()
            except RuntimeError as error:
                st.error(str(error))
