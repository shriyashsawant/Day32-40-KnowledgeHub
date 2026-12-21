"""Save and read complete conversations in chronological order."""

from sqlalchemy import select

from knowledge_hub.data.database import SessionLocal
from knowledge_hub.data.database_models import ChatMessage, ChatSession


def save_session(session_id: str, user_id: str) -> None:
    """Create a conversation or verify it belongs to this demo identity."""
    with SessionLocal.begin() as db:
        session = db.get(ChatSession, session_id)
        if session:
            if session.user_id != user_id:
                raise PermissionError("This conversation belongs to another demo user.")
            return

        # Old messages without an owner must never be attached to a new user.
        if db.scalar(select(ChatMessage.id).filter_by(session_id=session_id).limit(1)):
            raise PermissionError("This conversation has no recorded owner. Start a new session.")
        db.add(ChatSession(session_id=session_id, user_id=user_id))


def save_message(session_id: str, role: str, content: str, sources=None) -> None:
    """Append one user or assistant message, with any citations."""
    with SessionLocal.begin() as db:
        db.add(ChatMessage(session_id=session_id, role=role, content=content, sources=sources or []))


def load_messages(session_id: str) -> list[dict]:
    """Read all messages in the session, oldest first."""
    query = select(ChatMessage).filter_by(session_id=session_id).order_by(ChatMessage.id)
    with SessionLocal() as db:
        return [
            {
                "role": row.role,
                "content": row.content,
                "sources": row.sources or [],
                "created_at": row.created_at,
            }
            for row in db.scalars(query)
        ]


def list_sessions(user_id: str | None = None) -> list[dict]:
    """List conversations for the history page."""
    query = select(ChatSession).order_by(ChatSession.created_at.desc())
    if user_id:
        query = query.filter_by(user_id=user_id)
    with SessionLocal() as db:
        return [
            {"session_id": row.session_id, "user_id": row.user_id, "created_at": row.created_at}
            for row in db.scalars(query)
        ]
