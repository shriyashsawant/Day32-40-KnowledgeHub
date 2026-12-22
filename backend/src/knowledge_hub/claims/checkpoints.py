import sqlite3
from functools import lru_cache

from langgraph.checkpoint.sqlite import SqliteSaver

from knowledge_hub.config.settings import SQLITE_DB_PATH


@lru_cache(maxsize=1)
def get_checkpointer() -> SqliteSaver:
    """Reuse a SQLite checkpointer so paused assessments can resume across restarts."""
    return SqliteSaver(sqlite3.connect(SQLITE_DB_PATH, check_same_thread=False))
