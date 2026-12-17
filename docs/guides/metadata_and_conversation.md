# Metadata and conversation context

## Goal

Extend the same search project with document filters, a short conversation context, and a tiny source-backed relationship graph.

## What was implemented

The current metadata filters are in `src/knowledge_hub/retrieve/metadata.py`. Chat sessions, full messages, and rolling summaries are stored in `data/knowledgehub_chat.sqlite`. The API uses the summary plus the latest 20 messages for follow-up context; after 20 unsummarized messages it refreshes the summary without deleting the transcript.

## Why

Filters show how to narrow a search to a relevant team or document type. Short session context helps understand “what about that?” without mixing different users' conversations. Explicit relationships can answer small connection questions that a list of search passages may not express clearly.

## Flow

```mermaid
flowchart TD
    D[Tagged documents] --> F[Filter by metadata]
    U[Question and session ID] --> C[Add short follow-up context]
    C --> F
    F --> P[Return passages and citations]
    G[Hand-checked source relationships] --> N[Find neighbors or path]
    N --> E[Show relationship with source]
```

## Main code

- `src/knowledge_hub/retrieve/metadata.py` validates retrieval filters.
- `src/knowledge_hub/retrieve/retrieval.py` applies retrieval and source filtering.
- `src/knowledge_hub/data/chat_history.py` stores sessions, messages, summary, and summary cursor in SQLite.
- `scripts/streamlit_app.py` sends the session ID with each chat turn and displays the stored transcript.

```bash
python -m pytest tests/test_metadata.py tests/test_streamlit_app.py -q
```

## What to check

The tests cover metadata filtering, SQLite chat context/summary behavior, and API forwarding. Persistent relationship-graph retrieval is not part of the current application.

## Keep in mind

The role allowlist is fixed in local example code; a real application must get permissions from verified user identity. The chat store is persistent local SQLite, but is not a multi-host production conversation store. The relationship-graph example is not GraphRAG or a graph database.
