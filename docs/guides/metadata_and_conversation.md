# Document access and conversation history

[Search](../../backend/src/knowledge_hub/retrieve/search.py) filters by document type before ranking. Only reviewers can retrieve historical cases. The [metadata helper](../../backend/src/knowledge_hub/retrieve/metadata.py) supports the separate sample-document exercises.

FastAPI stores the full conversation in SQLite, grouped by session ID. The next turn receives every user and assistant message in order. Tool calls stay inside the current graph run. Source references are saved with the answer.

The API rejects reuse of a conversation under a different demo identity. This is a training feature and the demo has no authentication. Longer sessions use more tokens.

See [chat history](../../backend/src/knowledge_hub/data/chat_history.py), [models](../../backend/src/knowledge_hub/data/models.py) and [tests](../../tests/test_chat_history.py).
