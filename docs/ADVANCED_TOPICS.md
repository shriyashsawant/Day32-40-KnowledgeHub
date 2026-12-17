# Scope and boundaries

This repository focuses on local RAG, typed tool execution, and human-reviewed synthetic claims. It intentionally excludes MCP integrations and cross-encoder reranking.

## Implemented

- PDF ingestion with manifest metadata, Chroma persistence, and dense/BM25/RRF retrieval.
- FastAPI chat: a single LangGraph agent with typed bound tools, deterministic RAG/lookups, and a grounded response.
- Streamlit as an HTTP client of the API, not as a direct model/retriever client.
- Deterministic JSON-backed claims, policy, coverage-rule, and rate-card tools.
- Human review pause/resume and a local SQLite decision audit.

## Not production features

The API has no authentication. The Customer, Claims Officer, and Claims Reviewer selectors are local training conveniences, not authorization. Chat history and assessment checkpoints persist in local SQLite, but are not shared production stores. Chroma is a local index. Redis, distributed checkpoints, and production identity are outside scope.

## Short SME explanation

> The demo retrieves fictional policy and procedure documents from Chroma, uses JSON-backed tools for claim and policy facts, and keeps claim decisions behind a human review step. Streamlit calls FastAPI; chat uses one LangGraph tool-calling agent with a message reducer. The separate assessment workflow uses LangGraph for reviewer pause/resume.
