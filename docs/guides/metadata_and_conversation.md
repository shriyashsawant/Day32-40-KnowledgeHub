# Metadata and conversation context

## Goal

Extend the same search project with document filters, a short conversation context, and a tiny source-backed relationship graph.

## What was implemented

The current metadata filters are in `src/knowledge_hub/retrieve/metadata.py`; retrieval applies the caller-provided source-group allowlist. The former standalone conversation-memory and hand-built relationship-graph modules were removed in the refactor.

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
- `scripts/streamlit_app.py` stores local chat sessions and messages.

```bash
python -m pytest tests/test_metadata.py tests/test_streamlit_app.py -q
```

## What to check

The current tests cover metadata filtering and chat session behavior. Persistent relationship-graph retrieval is not part of the current application.

## Keep in mind

The allowlist is fixed in local example code; a real application must get permissions from verified user identity. The session history disappears when the process stops. The graph is hand-written and is not GraphRAG, a graph database, or persistent memory.
