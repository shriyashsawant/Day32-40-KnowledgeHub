"""Streamlit entry point. Each page lives in frontend.ui."""

import uuid
from pathlib import Path

import streamlit as st
from frontend.ui.timeline import render_assignment
from knowledge_hub.data.claim_intake import CUSTOMERS

from frontend.ui.dashboard import render_dashboard
from frontend.ui.chat import render_chat_page
from frontend.ui.claims import render_claims_page
from frontend.ui.history import render_history_page
from frontend.ui.intake import render_file_claim_page, render_intake_page
from frontend.ui.review import render_review_page


def allowed_groups_for_user(user_id: str) -> list[str]:
    """Return the source_group values a user is allowed to read."""
    lower = user_id.strip().lower()
    if lower == "claims_reviewer":
        return ["shared", "claims_officer", "claims_reviewer"]
    if lower == "claims_officer":
        return ["shared", "claims_officer"]
    if lower == "customer":
        return ["shared"]
    return []


def main() -> None:
    st.set_page_config(page_title="KnowledgeHub · Motor claims", page_icon=":material/shield:", layout="wide")
    st.html(Path(__file__).parent / "ui" / "theme.css")

    with st.sidebar:
        st.html('<div class="kh-logo"><i><b></b><b></b><b></b></i>KnowledgeHub</div>')
        role = st.selectbox(
            "Role",
            ["customer", "claims_officer", "claims_reviewer"],
            index=0,
            format_func=lambda selected_role: {
                "customer": "Customer",
                "claims_officer": "Claims Officer",
                "claims_reviewer": "Claims Reviewer",
            }[selected_role],
            help="Choose a demo persona",
        )
        if role == "customer":
            customer_id = st.selectbox(
                "Customer user ID",
                CUSTOMERS,
                help="Demo identity selector; it is not a login or authentication mechanism.",
            )
        else:
            customer_id = ""
        user_id = customer_id if role == "customer" else role
        active_identity = f"{role}:{user_id}"
        if st.session_state.get("active_identity") != active_identity:
            for key in ("pending_review", "last_decision", "decision_notice", "selected_request",
                        "recent_claim_id", "submitted_request", "intake_notice", "assessment_failure", "failed_chat"):
                st.session_state.pop(key, None)
            st.session_state["session_id"] = "sess-" + uuid.uuid4().hex
            st.session_state["active_identity"] = active_identity
            st.session_state["navigation"] = "Overview"
        session_id = st.session_state["session_id"]
        st.divider()
        pages = {
            "customer": ["Overview", "File a claim", "Chat"],
            "claims_officer": ["Overview", "Pending requests", "Claim records", "Assign requests", "Chat"],
            "claims_reviewer": ["Overview", "Review", "History", "Chat"],
        }[role]
        page = st.radio("Workspace", pages, key="navigation")
        st.divider()
        st.caption("Training workspace · Fictional data only. Role selection does not verify identity.")
        with st.expander("Session details"):
            st.caption(session_id)
            st.caption("Groups · " + ", ".join(allowed_groups_for_user(role)))

    st.html('<div class="kh-tag">Motor insurance &nbsp; / &nbsp; ' + role.replace("_", " ") + '</div>')
    if page != "File a claim":
        st.session_state.pop("submitted_request", None)
    if page == "Overview":
        render_dashboard(role, customer_id)
    elif page == "Chat":
        render_chat_page(session_id, role, customer_id)
    elif page == "File a claim":
        render_file_claim_page(customer_id)
    elif page == "Claim records":
        render_claims_page()
    elif page == "Pending requests":
        render_intake_page()
    elif page == "Assign requests":
        render_assignment()
    elif page == "Review":
        render_review_page(user_id)
    elif page == "History":
        render_history_page(user_id)


if __name__ == "__main__":
    main()
