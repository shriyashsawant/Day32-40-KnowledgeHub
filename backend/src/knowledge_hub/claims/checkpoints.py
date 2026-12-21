"""LangGraph requires a native SQLite connection for persistent graph state."""

import sqlite3
from functools import lru_cache

from langgraph.checkpoint.sqlite import SqliteSaver

from knowledge_hub.config.settings import SQLITE_DB_PATH


@lru_cache(maxsize=1)
def get_checkpointer() -> SqliteSaver:
    return SqliteSaver(sqlite3.connect(SQLITE_DB_PATH, check_same_thread=False))
