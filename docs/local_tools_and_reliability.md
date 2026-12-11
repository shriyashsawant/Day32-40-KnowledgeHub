# Local tools and reliability

## Tool execution

The project uses local Python tools and LangGraph directly; it does not include an MCP server/client. In `chat_graph.py`, a supervisor extracts and validates one typed plan, LangGraph dispatches selected worker agents in fixed order, and a writer summarizes results. Each worker uses LangChain `create_agent` with one scoped tool; its tool input is fixed from validated state and middleware limits execution to one call.

The Streamlit client posts to FastAPI `/chat`. FastAPI invokes the graph and returns the final answer plus citations. The model is not exposed to arbitrary Python or filesystem access.

## Data boundaries

- Policies, SOPs, and historical claim PDFs are loaded from the source manifest, chunked with metadata, and embedded in the `knowledgehub_claims` Chroma collection.
- Structured `claims.json`, `policies.json`, `coverage_rules.json`, and `rate_card.json` remain JSON source-of-truth data and are read by deterministic tools.
- Historical claim PDFs are filtered out before dense and BM25 candidate ranking for officer roles.
- Estimates are indicative training examples; a missing contractor is reported as missing rather than inferred.

## Local run

```bash
python -m scripts.ingest_claims_pack
python -m uvicorn knowledge_hub.api:app --host 127.0.0.1 --port 8001
python -m streamlit run scripts/streamlit_app.py
```

Port 8000 is also supported when available; set `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000` for Streamlit when selecting it.

The optional ADK comparison remains separate from the main request path. SQLite review audit events persist locally; graph checkpoints are in memory. No authentication is configured, so the API is for local fictional-data training only.
