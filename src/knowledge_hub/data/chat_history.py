"""SQLite persistence for chat transcripts and rolling conversation summaries."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from knowledge_hub.config.settings import PROJECT_ROOT

CHAT_DB = PROJECT_ROOT / "data" / "knowledgehub_chat.sqlite"
SUMMARY_AFTER_MESSAGES = 20
RECENT_MESSAGES = 20


def _connect() -> sqlite3.Connection:
    Path(CHAT_DB).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(CHAT_DB, timeout=5)
    connection.execute(
        """CREATE TABLE IF NOT EXISTS chat_sessions (
            session_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
            created_at TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '',
            summarized_message_id INTEGER NOT NULL DEFAULT 0)"""
    )
    columns = {row[1] for row in connection.execute("PRAGMA table_info(chat_sessions)")}
    if "summary" not in columns:
        connection.execute("ALTER TABLE chat_sessions ADD COLUMN summary TEXT NOT NULL DEFAULT ''")
    if "summarized_message_id" not in columns:
        connection.execute(
            "ALTER TABLE chat_sessions ADD COLUMN summarized_message_id INTEGER NOT NULL DEFAULT 0"
        )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
            role TEXT NOT NULL, content TEXT NOT NULL, sources TEXT,
            created_at TEXT NOT NULL)"""
    )
    connection.commit()
    return connection


def save_session(session_id: str, user_id: str) -> None:
    with _connect() as db:
        db.execute(
            "INSERT OR IGNORE INTO chat_sessions (session_id,user_id,created_at) VALUES (?,?,?)",
            (session_id, user_id, datetime.now(timezone.utc).isoformat()),
        )


def save_message(session_id: str, role: str, content: str, sources: list | None = None) -> None:
    with _connect() as db:
        db.execute(
            """INSERT INTO chat_messages (session_id,role,content,sources,created_at)
               VALUES (?,?,?,?,?)""",
            (session_id, role, content, json.dumps(sources or []),
             datetime.now(timezone.utc).isoformat()),
        )


def load_messages(session_id: str) -> list[dict]:
    with _connect() as db:
        rows = db.execute(
            """SELECT role,content,sources,created_at FROM chat_messages
               WHERE session_id=? ORDER BY id""", (session_id,),
        ).fetchall()
    return [
        {"role": role, "content": content, "sources": json.loads(sources or "[]"),
         "created_at": created}
        for role, content, sources, created in rows
    ]


def chat_context(session_id: str) -> dict:
    """Return prior summary and recent messages, without deleting transcript."""
    with _connect() as db:
        row = db.execute(
            "SELECT summary,summarized_message_id FROM chat_sessions WHERE session_id=?",
            (session_id,),
        ).fetchone()
        if not row:
            return {"summary": "", "messages": [], "unsummarized": []}
        summary, summarized_id = row
        recent = db.execute(
            """SELECT id,role,content FROM chat_messages WHERE session_id=?
               ORDER BY id DESC LIMIT ?""", (session_id, RECENT_MESSAGES),
        ).fetchall()
        unsummarized = db.execute(
            """SELECT id,role,content FROM chat_messages WHERE session_id=? AND id>?
               ORDER BY id""", (session_id, summarized_id),
        ).fetchall()
    return {
        "summary": summary,
        "messages": [{"role": r, "content": c} for _, r, c in reversed(recent)],
        "unsummarized": [{"id": i, "role": r, "content": c} for i, r, c in unsummarized],
    }


def save_summary(session_id: str, summary: str, through_message_id: int) -> None:
    with _connect() as db:
        db.execute(
            """UPDATE chat_sessions SET summary=?,summarized_message_id=?
               WHERE session_id=?""", (summary, through_message_id, session_id),
        )


def list_sessions(user_id: str | None = None) -> list[dict]:
    with _connect() as db:
        if user_id:
            rows = db.execute(
                """SELECT session_id,user_id,created_at FROM chat_sessions
                   WHERE user_id=? ORDER BY created_at DESC""", (user_id,),
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT session_id,user_id,created_at FROM chat_sessions ORDER BY created_at DESC"
            ).fetchall()
    return [{"session_id": sid, "user_id": uid, "created_at": created}
            for sid, uid, created in rows]
