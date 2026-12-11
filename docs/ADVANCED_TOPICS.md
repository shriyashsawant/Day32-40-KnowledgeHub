# Scope and boundaries

This repository focuses on local RAG, typed tool execution, and human-reviewed synthetic claims. It intentionally excludes MCP integrations and cross-encoder reranking.

## Implemented

- PDF ingestion with manifest metadata, Chroma persistence, and dense/BM25/RRF retrieval.
- FastAPI-hosted supervisor/worker LangGraph chat: typed intent extraction, Python validation, fixed-priority dispatch, and one-call-scoped LangChain `create_agent` workers.
- Streamlit as an HTTP client of the API, not as a direct model/retriever client.
- Deterministic JSON-backed claims, policy, coverage-rule, and rate-card tools.
- Human review pause/resume and a local SQLite decision audit.

## Not production features

The API has no authentication. The Customer, Claims Officer, and Claims Reviewer selectors are local training conveniences, not authorization. Conversation history is not durable, graph checkpoints are in memory, and Chroma is a local index. Redis, distributed checkpoints, persistent cross-session memory, and production identity are outside scope.

## Short SME explanation

> The demo retrieves fictional policy and procedure documents from Chroma, uses exact JSON-backed tools for claim and estimate facts, and keeps claim decisions behind a human review step. Streamlit calls FastAPI; a LangGraph supervisor validates the request, dispatches selected LangChain worker agents, and returns their results to a writer.
