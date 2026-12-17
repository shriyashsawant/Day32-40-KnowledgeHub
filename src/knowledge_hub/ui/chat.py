import streamlit as st

from knowledge_hub.data.chat_history import load_messages as load_chat_messages
from knowledge_hub.ui.client import run_rag_agent
from knowledge_hub.sources import source_label


def show_sources(sources):
    if sources:
        with st.expander("Sources"):
            for label in dict.fromkeys(map(source_label, sources)):
                st.write("- " + label)


def render_chat_page(
    session_id: str,
    role: str,
    customer_id: str,
) -> None:
    st.header("Ask a question")
    st.write("Ask about insurance policies, claim procedures, or coverage rules.")
    st.caption("Gemini can search policy documents and check your registered claims.")

    messages = load_chat_messages(session_id)
    for message in messages:
        with st.chat_message(message["role"]):
            st.write(message["content"])
            show_sources(message["sources"])

    question = st.chat_input("Type your question here")
    if question:
        with st.chat_message("user"):
            st.write(question)

        try:
            result = run_rag_agent(question, role, customer_id, session_id)
            answer = result.get("answer", "No answer generated.")
            sources = result.get("sources", [])

            with st.chat_message("assistant"):
                st.write(answer)
                show_sources(sources)
        except PermissionError as error:
            st.error(str(error))
        except Exception as error:
            st.error("Could not answer the question: " + str(error))
