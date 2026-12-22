"""Streamlit entry point. Each page lives in frontend.ui."""

import uuid
from pathlib import Path

import streamlit as st

from frontend.ui import client
from frontend.ui.dashboard import render_dashboard
from frontend.ui.chat import render_chat_page
from frontend.ui.claims import render_claims_page
from frontend.ui.history import render_history_page
from frontend.ui.intake import render_file_claim_page, render_intake_page
from frontend.ui.review import render_review_page
from frontend.ui.client import login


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

    token = st.session_state.get("access_token")
    auth_user = None
    if token:
        try:
            auth_user = client.get("/auth/me")
        except RuntimeError as error:
            if st.session_state.get("access_token"):
                st.error(str(error))
                return
            st.warning("Your session expired. Please sign in again.")
    if not auth_user:
        st.title("KnowledgeHub sign in")
        st.caption("Sign in to open your claims workspace.")
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign in", type="primary")
        if submitted:
            try:
                signed_in = login(username.strip(), password)
                st.session_state["access_token"] = signed_in["access_token"]
                st.rerun()
            except RuntimeError as error:
                st.error(str(error))
        st.info("Demo accounts: officer/officer, reviewer/reviewer, customer/customer")
        return

    role = auth_user["role"]
    username = auth_user["username"]
    customer_ids = client.get("/auth/customer-profiles")["customers"] if role == "customer" else []

    with st.sidebar:
        st.html('<div class="kh-logo"><i><b></b><b></b><b></b></i>KnowledgeHub</div>')
        st.write(f"Signed in: **{username}**")
        if role == "customer":
            customer_id = st.selectbox(
                "Customer user ID",
                customer_ids,
                help="Choose a fictional customer profile for this demo.",
            )
        else:
            customer_id = ""
        user_id = customer_id if role == "customer" else username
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
            "claims_officer": ["Overview", "Pending requests", "Claim records", "Chat"],
            "claims_reviewer": ["Overview", "Review", "History", "Chat"],
        }[role]
        page = st.radio("Workspace", pages, key="navigation")
        st.divider()
        st.caption("Training workspace · Fictional data only.")
        if st.button("Sign out"):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()
        with st.expander("Session details"):
            st.caption(session_id)
            st.caption("Groups · " + ", ".join(allowed_groups_for_user(role)))
            request_id = st.session_state.get("last_api_request_id")
            if request_id:
                st.caption("Last API request · " + request_id)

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
    elif page == "Review":
        render_review_page(user_id)
    elif page == "History":
        render_history_page()


if __name__ == "__main__":
    main()
