# API layer: FastAPI service and chat orchestration.
from knowledge_hub.api.api import app
from knowledge_hub.chat.chat_agent import answer_chat

__all__ = ["app", "answer_chat"]
