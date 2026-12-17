import streamlit as st

from knowledge_hub.data.chat_history import list_sessions as list_chat_sessions
from knowledge_hub.data.reviews import review_audit_for_claim


def render_history_page(user_id: str) -> None:
    st.header("History")
    st.write("View past chat sessions and claim review decisions.")

    st.subheader("Chat sessions")
    sessions = list_chat_sessions(user_id if user_id else None)
    if sessions:
        for session in sessions:
            st.write("Session " + session["session_id"] + " — user " + session["user_id"] + " — " + session["created_at"])
    else:
        st.write("No chat sessions found.")

    st.divider()
    st.subheader("Claim review history")
    st.caption(
        "Each review is a prepared assessment request. Requests without a decision "
        "were started but have no reviewer outcome recorded."
    )
    claim_id = st.text_input("Claim ID for history", value="", placeholder="e.g. CLM-1004")
    if st.button("Show claim history"):
        history = review_audit_for_claim(claim_id.strip())
        reviews = history.get("reviews", []) if history.get("ok") else []
        if reviews:
            for review in reviews:
                request = review.get("request", {})
                decisions = review.get("decisions", [])
                status = decisions[-1].get("new_status", "decision_not_recorded") if decisions else "decision_not_recorded"
                with st.expander(
                    f"Review {review.get('review_id')} · {status.replace('_', ' ').title()} · "
                    f"{review.get('created_at', '')}"
                ):
                    st.markdown(f"**Claim:** {request.get('claim_id', '')}")
                    recommendation = request.get("recommendation", "not recorded")
                    st.markdown(
                        f"**Recommendation:** {recommendation.replace('_', ' ').title()}"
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
