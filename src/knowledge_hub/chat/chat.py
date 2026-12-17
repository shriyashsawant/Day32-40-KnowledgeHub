"""Prepare a conversation, ask Gemini and attach the sources its tools used."""

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from knowledge_hub.chat.graph import build_chat_graph
from knowledge_hub.chat.prompt import system_prompt
from knowledge_hub.chat.tools import build_tools
from knowledge_hub.config.settings import CHAT_MODEL
from knowledge_hub.data.chat_history import load_messages, save_message, save_session
from knowledge_hub.sources import collect_sources, source_label


def _content_as_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            str(item.get("text", "")) if isinstance(item, dict) else str(item)
            for item in content
            if not isinstance(item, dict) or "text" in item
        )
    return str(content)


def answer_chat(question: str, role="claims_officer", customer_id=None, history=None) -> dict:
    """Gemini decides whether the question needs a tool or a conversational reply."""
    if not question.strip():
        raise ValueError("Question cannot be empty.")
    tools = build_tools(role, customer_id)
    model = ChatGoogleGenerativeAI(model=CHAT_MODEL, temperature=0, timeout=15, max_retries=2)
    graph = build_chat_graph(model.bind_tools(tools), tools)

    messages = [SystemMessage(content=system_prompt(role))]
    for row in history or []:
        message = HumanMessage if row["role"] == "user" else AIMessage
        messages.append(message(content=row["content"]))
    messages.append(HumanMessage(content=question))

    result = graph.invoke({"messages": messages}, config={"recursion_limit": 16})
    answer = _content_as_text(result["messages"][-1].content)
    sources = collect_sources(result["messages"])
    citations = [f"[{source_label(item)}]" for item in sources]
    missing = [citation for citation in citations if citation not in answer]
    if missing:
        answer = f"{answer.rstrip()}\n\nSources: {', '.join(missing)}"
    return {"answer": answer, "route": "tool_agent", "sources": sources}


def chat_turn(question: str, role: str, customer_id: str | None, session_id: str) -> dict:
    """The API owns persistence. Store each message once, including repeated questions."""
    if role == "customer" and not customer_id:
        raise ValueError("A selected customer ID is required for customer chat.")
    if not question.strip():
        raise ValueError("Question cannot be empty.")
    user_id = customer_id if role == "customer" else role
    save_session(session_id, user_id)
    history = load_messages(session_id)
    save_message(session_id, "user", question)
    result = answer_chat(question, role, customer_id, history)
    save_message(session_id, "assistant", result["answer"], result["sources"])
    return {**result, "session_id": session_id}
