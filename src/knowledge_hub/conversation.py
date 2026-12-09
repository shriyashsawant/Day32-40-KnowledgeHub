# Import a regular expression for identifying simple follow-up references.
import re
# Import a small local dictionary type for session-scoped conversation history.
from collections import defaultdict
# Import type hints for concise, readable message records.
from typing import TypedDict
# Import the grounded answer pipeline.
from knowledge_hub.rag import answer_question

# Describe one plain-text conversation turn.
class Turn(TypedDict):
    # Store whether the text came from the user or assistant.
    role: str
    # Store the text that belongs to this role.
    content: str

# Keep short histories separated by session ID in process memory.
class ConversationStore:
    # Create an empty history mapping for each unseen session.
    def __init__(self, max_turns: int = 8):
        # Reject a history size that cannot retain a useful exchange.
        if max_turns < 2:
            raise ValueError("max_turns must be at least 2")
        # Store the limit and create a private per-session mapping.
        self.max_turns = max_turns
        # Use a new list when a session ID is first seen.
        self._history: dict[str, list[Turn]] = defaultdict(list)

    # Return a copy so callers cannot modify another session's history.
    def get(self, session_id: str) -> list[Turn]:
        # Reject blank IDs so all users cannot collapse into one default session.
        if not session_id.strip():
            raise ValueError("session_id cannot be empty")
        # Return a shallow copy of the requested session's turns.
        return list(self._history[session_id])

    # Append one turn and keep only the newest configured number of turns.
    def add(self, session_id: str, role: str, content: str) -> None:
        # Validate the session identifier before writing any memory.
        if not session_id.strip():
            raise ValueError("session_id cannot be empty")
        # Store only the two roles used by this teaching example.
        if role not in {"user", "assistant"}:
            raise ValueError("role must be 'user' or 'assistant'")
        # Reject empty content so a blank turn cannot become query context.
        if not content.strip():
            raise ValueError("content cannot be empty")
        # Append this turn to the selected session only.
        self._history[session_id].append({"role": role, "content": content.strip()})
        # Keep the newest turns to bound the in-memory history.
        self._history[session_id] = self._history[session_id][-self.max_turns:]

# Add the last user topic when a follow-up contains an unresolved reference.
def contextualize_query(question: str, history: list[Turn]) -> str:
    # Keep the original query unchanged when it already stands on its own.
    if not history or not re.search(r"\b(it|that|those|they|there|same|change)\b", question, re.IGNORECASE):
        return question
    # Find the most recent user topic in the session's own history.
    previous_user_questions = [turn["content"] for turn in history if turn["role"] == "user"]
    # Keep the original query when there is no earlier user question to resolve.
    if not previous_user_questions:
        return question
    # Combine the latest topic and follow-up for better retrieval matching.
    return f"Earlier question: {previous_user_questions[-1]} Follow-up: {question}"

# Answer one turn using session history for retrieval while retaining the original question.
def answer_in_session(session_id: str, question: str, store: ConversationStore, answer_fn=answer_question, **answer_options) -> dict:
    # Read only the selected session's history.
    history = store.get(session_id)
    # Create a retrieval query that includes the last topic when needed.
    retrieval_query = contextualize_query(question, history)
    # Retrieve with contextualized text but generate against the original question.
    result = answer_fn(question, retrieval_query=retrieval_query, **answer_options)
    # Save the user's exact follow-up after retrieval has been prepared.
    store.add(session_id, "user", question)
    # Save the generated answer for transparent turn-by-turn history.
    store.add(session_id, "assistant", str(result["answer"]))
    # Return the answer with both queries and history for traceability.
    return {**result, "retrieval_query": retrieval_query, "history_used": history}
