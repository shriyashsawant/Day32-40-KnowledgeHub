import streamlit as st

from frontend.ui import client
from frontend.ui.client import run_rag_agent
from frontend.ui.estimate import RATE_CARD_URL
from knowledge_hub.sources import source_label


def show_sources(sources):
    """Display distinct citations and link to the repair rate card."""
    if sources:
        with st.expander("Sources"):
            for label in dict.fromkeys(map(source_label, sources)):
                if label.startswith("rate_card.json,"):
                    st.markdown(f"- [{label}]({RATE_CARD_URL})")
                else:
                    st.write("- " + label)


def render_chat_page(
    session_id: str,
    role: str,
    customer_id: str,
) -> None:
    """Show saved messages and handle new questions or retries."""
    st.header("Claims assistant")
    st.caption("Ask about a policy, check a claim or explore a repair estimate. Verify important details in the sources.")

    try:
        messages = client.get(
            f"/chat/sessions/{session_id}/messages",
            {"customer_id": customer_id if role == "customer" else None},
        ).get("messages", [])
    except RuntimeError as error:
        st.error(str(error))
        return
    suggestion = None
    if not messages:
        st.html("""<div class="kh-welcome"><strong>How can I help with your claim?</strong>
                 <p>Choose a starting question or write your own below.</p></div>""")
        questions = [
            "Which photos should I provide?",
            "How do I report vehicle damage?",
            {
                "customer": "Show my registered claims",
                "claims_officer": "Estimate repairs for CLM-1001",
                "claims_reviewer": "Show claims sent for review",
            }[role],
        ]
        for column, question in zip(st.columns(3), questions):
            if column.button(question, width="stretch"):
                suggestion = question
    for message in messages:
        with st.chat_message(message["role"]):
            st.write(message["content"])
            show_sources(message["sources"])

    question = st.chat_input("Ask a question about your claim…") or suggestion
    offset = len(messages)
    retry = None
    failure = st.session_state.get("failed_chat")
    if failure and not question:
        failed_question, offset, error = failure
        if len(messages) == offset + 2 and messages[-1]["role"] == "assistant":
            st.session_state.pop("failed_chat")
            return
        st.error(error)
        if st.button("Retry answer"):
            question = failed_question
            retry = offset
    if question:
        st.session_state.pop("failed_chat", None)
        if offset == len(messages):
            st.chat_message("user").write(question)

        with st.chat_message("assistant"):
            waiting = st.empty()
            waiting.markdown("**Working on your question…**")
            try:
                with st.spinner("Waiting for Gemini and any tools it requests", show_time=True):
                    result = run_rag_agent(question, role, customer_id, session_id, retry)
                if retry is not None:
                    st.rerun()
                waiting.empty()
                st.write(result.get("answer", "No answer generated."))
                show_sources(result.get("sources", []))
            except (PermissionError, RuntimeError, ValueError) as error:
                st.session_state["failed_chat"] = (question, offset, f"Could not answer {question!r}. {error}")
                st.rerun()
