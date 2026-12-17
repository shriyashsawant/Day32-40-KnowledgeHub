# KnowledgeHub implementation audit

This page records the current repository behavior rather than treating an older course outline as the live architecture.

## Current state

- The manifest lists 19 PDF originals: six policies, five SOPs, and eight historical case summaries. The ingestion command indexes those originals, not TXT mirrors.
- The claims index can be rebuilt with `python -m backend.scripts.ingest_claims_pack`; generated Chroma files are local runtime data.
- Every indexed chunk carries document ID, source type, title, version, department, access level, source group, source ID, page, and section metadata.
- Claims/policy/rules/rate-card JSON remains structured and is consumed by deterministic tools; it is not embedded.
- Streamlit posts to FastAPI `/chat`; Gemini selects tools based on the conversation.
- Retrieval is dense + BM25 + RRF with metadata filtering before ranking. MCP and cross-encoder reranking are excluded.
- The API is local-only and unauthenticated. Role values are not production authorization.

## Source map

| Responsibility | Implementation |
|---|---|
| PDF ingestion and chunk metadata | `backend/scripts/ingest_claims_pack.py`, `loaders.py`, `chunking.py` |
| Chroma storage and hybrid retrieval | `vector_store.py`, `retrieval.py`, `claims_service.py` |
| JSON-backed claim and coverage tools | `claims_data.py`, `claims_service.py`, `chat/chat.py` |
| LangGraph chat loop and tool routing | `chat/graph.py`, `chat/chat.py`, `chat/tools.py` |
| HTTP chat/review endpoints | `api.py` |
| Browser client | `frontend/app.py` |
| Human-review and audit | `assessment.py`, `reviews.py` |

## Verification

Run `python -m pytest -q` for the offline test suite. Gemini chat and PDF embedding require a configured API key; ingestion can be run with `python -m backend.scripts.ingest_claims_pack`. The local Chroma database, virtual environment, and secrets must not be committed.
