# Local tools and reliability

## Tool execution

The project uses local Python tools and LangGraph; it does not include an MCP server/client. Chat in `src/knowledge_hub/chat/chat.py` is one LangGraph tool-calling agent with typed deterministic RAG and lookup tools, an `add_messages` reducer, and no nested worker agents.

The Streamlit client posts to FastAPI `/chat` with its session ID. FastAPI returns the answer plus citations. The model is not exposed to arbitrary Python or filesystem access. General coverage questions retrieve policy wording without requiring a claim ID; an exact claim-specific coverage check uses an identified claim.

## Data boundaries

- Policies, SOPs, and historical claim PDFs are loaded from the source manifest, chunked with metadata, and embedded in the `knowledgehub_claims` Chroma collection.
- Structured `claims.json`, `policies.json`, `coverage_rules.json`, and `rate_card.json` remain JSON source-of-truth data and are read by deterministic tools.
- Historical claim PDFs are filtered out before dense and BM25 candidate ranking for officer roles.
- Estimates are indicative training examples; a missing contractor is reported as missing rather than inferred.

## Local run

```bash
python -m scripts.ingest_claims_pack
python -m uvicorn knowledge_hub.api.api:app --host 127.0.0.1 --port 8001
python -m streamlit run scripts/streamlit_app.py
```

Port 8000 is also supported when available; set `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000` for Streamlit when selecting it.

Chat, intake, review audit, and LangGraph checkpoint tables share `data/knowledgehub.sqlite`. The application does not read or migrate the former split database files; keep any needed records in the shared database before removing those legacy files. No authentication is configured, so the API is for local fictional-data training only.
