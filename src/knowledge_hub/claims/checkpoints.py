"""Shared process-local handle to the persistent SQLite LangGraph checkpointer."""

from functools import lru_cache

from langgraph.checkpoint.sqlite import SqliteSaver

from knowledge_hub.config.settings import PROJECT_ROOT

_context = None


@lru_cache(maxsize=1)
def get_checkpointer() -> SqliteSaver:
    global _context
    path = PROJECT_ROOT / "data" / "knowledgehub_checkpoints.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    _context = SqliteSaver.from_conn_string(str(path))
    return _context.__enter__()
