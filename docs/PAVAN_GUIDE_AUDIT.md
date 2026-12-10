# KnowledgeHub implementation audit

This page records the current repository behavior rather than treating an older course outline as the live architecture.

## Current state

- The manifest lists 19 PDF originals: six policies, five SOPs, and eight historical case summaries. The ingestion command indexes those originals, not TXT mirrors.
- A local rebuild produced 19 pages and 31 Chroma chunks in `knowledgehub_claims`. The local database is ignored by Git and can be rebuilt with `python -m scripts.ingest_claims_pack`.
- Every indexed chunk carries document ID, source type, title, version, department, access level, source group, source ID, page, and section metadata.
- Claims/policy/rules/rate-card JSON remains structured and is consumed by deterministic tools; it is not embedded.
- Streamlit posts to FastAPI `/chat`; FastAPI invokes a route-aware LangGraph agent with bound tools and conditional tool execution.
- Retrieval is dense + BM25 + RRF with metadata filtering before ranking. MCP and cross-encoder reranking are excluded.
- The API is local-only and unauthenticated. Role values are not production authorization.

## Source map

| Responsibility | Implementation |
|---|---|
| PDF ingestion and chunk metadata | `scripts/ingest_claims_pack.py`, `loaders.py`, `chunking.py` |
| Chroma storage and hybrid retrieval | `vector_store.py`, `retrieval.py`, `claims_service.py` |
| JSON-backed claim and coverage tools | `claims_data.py`, `claims_service.py`, `chat_graph.py` |
| Routing, model tool binding, and conditional execution | `chat_graph.py` |
| HTTP chat/review endpoints | `day40_api.py` |
| Browser client | `scripts/day40_streamlit_app.py` |
| Human-review and audit | `day40_release.py`, `day39_reliability.py` |

## Verification

Run `python -m pytest -q` for the offline test suite. PDF embedding requires a Gemini API key and is exercised separately with `python -m scripts.ingest_claims_pack`. The local Chroma database, virtual environment, and secrets must not be committed.
