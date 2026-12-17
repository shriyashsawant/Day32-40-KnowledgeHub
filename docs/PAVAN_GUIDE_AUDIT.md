# KnowledgeHub implementation audit

This page records the current repository behavior rather than treating an older course outline as the live architecture.

## Current state

- The manifest lists 19 PDF originals: six policies, five SOPs, and eight historical case summaries. The ingestion command indexes those originals, not TXT mirrors.
- The claims index can be rebuilt with `python -m scripts.ingest_claims_pack`; generated Chroma files are local runtime data.
- Every indexed chunk carries document ID, source type, title, version, department, access level, source group, source ID, page, and section metadata.
- Claims/policy/rules/rate-card JSON remains structured and is consumed by deterministic tools; it is not embedded.
- Streamlit posts to FastAPI `/chat`; an LLM extracts a typed intent plan, Python validates it and directly runs selected deterministic functions, then an LLM writes a grounded answer.
- Retrieval is dense + BM25 + RRF with metadata filtering before ranking. MCP and cross-encoder reranking are excluded.
- The API is local-only and unauthenticated. Role values are not production authorization.

## Source map

| Responsibility | Implementation |
|---|---|
| PDF ingestion and chunk metadata | `scripts/ingest_claims_pack.py`, `loaders.py`, `chunking.py` |
| Chroma storage and hybrid retrieval | `vector_store.py`, `retrieval.py`, `claims_service.py` |
| JSON-backed claim and coverage tools | `claims_data.py`, `claims_service.py`, `api/chat.py` |
| Intent extraction, validation, deterministic tool dispatch | `api/chat.py` |
| HTTP chat/review endpoints | `api.py` |
| Browser client | `scripts/streamlit_app.py` |
| Human-review and audit | `assessment.py`, `reliability.py` |

## Verification

Run `python -m pytest -q` for the offline test suite. Gemini chat and PDF embedding require a configured API key; ingestion can be run with `python -m scripts.ingest_claims_pack`. The local Chroma database, virtual environment, and secrets must not be committed.
