import streamlit as st
from frontend.ui import client
from frontend.ui.timeline import show_timeline


def render_history_page() -> None:
    """Show past assessments and decisions for a reviewed claim."""
    st.header("History")
    st.write("View past chat sessions and claim review decisions.")

    st.subheader("Chat sessions")
    try:
        sessions = client.get("/chat/sessions").get("sessions", [])
    except RuntimeError as error:
        st.error(str(error))
        return
    if sessions:
        for session in sessions:
            st.write("Session " + session["session_id"] + " — user " + session["user_id"] + " — " + session["created_at"])
    else:
        st.write("No chat sessions found.")

    st.divider()
    st.subheader("Claim review history")
    st.caption(
        "Only the newest review for a claim can await a decision. Earlier reviews stay here for reference."
    )
    try:
        claim_ids = client.get("/cases/reviewed-claims").get("claim_ids", [])
    except RuntimeError as error:
        st.error(str(error))
        return
    if not claim_ids:
        st.info("No claims have been sent for review yet.")
        return
    claim_id = st.selectbox("Claim sent for review", claim_ids)
    if st.button("Show claim history"):
        show_timeline(claim_id)
        try:
            history = client.get(f"/cases/{claim_id.strip()}/audit")
        except RuntimeError as error:
            st.error(str(error))
            return
        reviews = history.get("reviews", []) if history.get("ok") else []
        if reviews:
            for review in reviews:
                request = review.get("request", {})
                decisions = review.get("decisions", [])
                if decisions:
                    status = decisions[-1]["new_status"]
                elif review["review_id"] == reviews[-1]["review_id"]:
                    status = "awaiting_review"
                else:
                    status = "superseded"
                with st.expander(
                    f"Review {review.get('review_id')} · {status.replace('_', ' ').title()} · "
                    f"{review.get('created_at', '')}"
                ):
                    st.markdown(f"**Claim:** {request.get('claim_id', '')}")
                    recommendation = request.get("recommendation", "not recorded")
                    st.markdown(
                        f"**Recommendation:** {recommendation.replace('_', ' ').title()}"
                    )
                    report = request.get("report")
                    if report:
                        if report.get("suggested_action"):
                            st.write("Suggested action · " + report["suggested_action"])
                        st.markdown("**Assessment summary:** " + report.get("summary", "—"))
                        st.markdown("**Coverage result:** " + report.get("coverage_result", "—"))
                        st.markdown(
                            "**Missing information:** "
                            + (", ".join(report.get("missing_information", [])) or "None")
                        )
                        citations = report.get("citations", [])
                        if citations:
                            st.markdown(
                                "**Cited pages:** "
                                + ", ".join(
                                    f"{item['document_id']} page {item['section']}"
                                    for item in citations
                                )
                            )
                    if not decisions:
                        st.info("No reviewer decision has been recorded for this request.")
                    for decision in decisions:
                        st.markdown("---")
                        st.markdown(
                            f"**Decision:** {decision.get('decision', '').replace('_', ' ').title()}"
                        )
                        st.markdown(f"**Reviewer:** {decision.get('reviewer_id', '—')}")
                        st.markdown(
                            f"**Status:** {decision.get('new_status', '—').replace('_', ' ').title()}"
                        )
                        st.markdown(f"**Date:** {decision.get('created_at', '—')}")
                        st.markdown(f"**Reason:** {decision.get('reason', '—')}")
        else:
            st.write("No review requests found for this claim.")
