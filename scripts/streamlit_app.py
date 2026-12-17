"""Streamlit entry point. Each page lives in knowledge_hub.ui."""

import uuid

import streamlit as st

from knowledge_hub.ui.chat import render_chat_page
from knowledge_hub.ui.claims import render_claims_page
from knowledge_hub.ui.history import render_history_page
from knowledge_hub.ui.intake import render_file_claim_page, render_intake_page
from knowledge_hub.ui.review import render_review_page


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
    st.set_page_config(page_title="KnowledgeHub", layout="wide")
    st.title("KnowledgeHub")
    st.write("Synthetic claims and knowledge review system. All data is fictional and for training only.")

    with st.sidebar:
        st.header("User context")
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
                ["customer-1001", "customer-1002"],
                help="Demo identity selector; it is not a login or authentication mechanism.",
            )
        else:
            customer_id = ""
        user_id = customer_id if role == "customer" else role
        st.caption(
            "Demo only: selecting an ID scopes customer claim data, but does not "
            "authenticate a real person."
        )
        active_identity = f"{role}:{user_id}"
        if st.session_state.get("active_identity") != active_identity:
            st.session_state["session_id"] = "sess-" + uuid.uuid4().hex
            st.session_state["active_identity"] = active_identity
        st.text_input("Session ID (auto-generated)", value=st.session_state["session_id"], disabled=True)
        session_id = st.session_state["session_id"]
        allowed_groups = allowed_groups_for_user(role)
        st.write("Allowed groups: " + ", ".join(allowed_groups))

        st.divider()
        st.header("Pages")
        pages = {
            "customer": ["Chat", "File a claim"],
            "claims_officer": ["Chat", "Claims", "Claim intake"],
            "claims_reviewer": ["Chat", "Review", "History"],
        }[role]
        page = st.radio("Go to", pages, index=0)

    if page == "Chat":
        render_chat_page(session_id, role, customer_id)
    elif page == "File a claim":
        render_file_claim_page(customer_id)
    elif page == "Claims":
        render_claims_page()
    elif page == "Claim intake":
        render_intake_page()
    elif page == "Review":
        render_review_page(user_id)
    elif page == "History":
        render_history_page(user_id)


if __name__ == "__main__":
    main()
