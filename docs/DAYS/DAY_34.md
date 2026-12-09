# Day 34 — Filter, follow up, and look up relationships

## Goal

Extend the same search project with document filters, a short conversation context, and a tiny source-backed relationship graph.

## What was implemented

The enterprise Markdown examples carry fields such as source group, document type, department, and access level. `metadata.py` applies exact-match filters and an application-selected group allowlist. `conversation.py` stores a few turns in memory and adds the latest question to simple follow-ups. `graph.py` holds a small hand-checked list of relationships and their source evidence.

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

- `metadata.py` validates filters and passes them to search.
- `conversation.py` keeps a bounded session history in process memory.
- `graph.py` demonstrates neighbors and shortest paths over a small explicit graph.
- `scripts/day34_demo.py` shows these examples.

```bash
python3.13 -m scripts.day34_demo
```

## What to check

The demo prints which query was sent for retrieval, the resulting sources, and graph relationships with evidence. Separate session IDs keep the short history separate.

## Keep in mind

The allowlist is fixed in local example code; a real application must get permissions from verified user identity. The session history disappears when the process stops. The graph is hand-written and is not GraphRAG, a graph database, or persistent memory.
