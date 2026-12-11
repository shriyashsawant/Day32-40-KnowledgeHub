# KnowledgeHub technical guide

## Runtime architecture

Streamlit is a thin browser client. It posts chat turns to FastAPI `/chat`; FastAPI invokes a deterministic multi-agent LangGraph in `src/knowledge_hub/chat_graph.py`. A planner extracts a typed request once; five specialist nodes run in fixed order; a writer produces the answer. There is no ReAct tool-call loop.

```mermaid
flowchart LR
  UI[Streamlit] --> API[FastAPI]
  API --> PLAN[Planner extracts request]
  PLAN --> CLAIM[Claim specialist]
  CLAIM --> RATE[Rate-card specialist]
  RATE --> POLICY[Policy specialist]
  POLICY --> COVER[Coverage specialist]
  COVER --> DOC[Document-retrieval specialist]
  CLAIM --> STATE[Shared graph state]
  RATE --> STATE
  POLICY --> STATE
  COVER --> STATE
  DOC --> STATE
  STATE --> WRITE[Writer agent]
  WRITE --> API
  API --> UI
```

The API has no authentication and is intended only for local synthetic-data training. Role values sent by the browser are not a production identity boundary.

## Data and ingestion

Run `python -m scripts.ingest_claims_pack` to ingest all 19 PDF originals listed by the dataset manifest: six policy PDFs, five SOP PDFs, and eight historical-claim PDFs. Text mirrors are not duplicated. `recursive_chunks()` preserves page metadata on every chunk. Each chunk carries document ID, source type, title, version, department, access level, source group, source ID, page number, and section.

The ingestion rebuilds only the `knowledgehub_claims` Chroma collection, reopens it, and verifies retrieval. The local build produced 19 source PDFs/pages and 31 chunks. Re-run ingestion when source PDFs or metadata change.

Structured JSON is intentionally **not embedded**:

- `claims.json` and `policies.json` are read for authoritative record details.
- `coverage_rules.json` drives deterministic coverage decisions.
- `rate_card.json` drives deterministic indicative estimates.
- workflow and evaluation JSON are fixtures for orchestration and tests.

These records remain inspectable and exact; vector similarity is not used for rule calculations.

## Retrieval and access filtering

The document tool uses dense Chroma similarity plus BM25 keyword search and Reciprocal Rank Fusion. There is no cross-encoder reranker. Role/source filters are applied before both dense and sparse candidate ranking. Historical claim passages are restricted to reviewer roles. Returned chunks preserve their document ID and page/section citation.

BM25 is built over the filtered chunk corpus per query in this learning implementation. Dense and sparse scores are not directly compared; RRF combines rank positions. The answer model receives the original user question and retrieved tool results, not arbitrary filesystem or database access.

## Structured tool flow

The planner returns a Pydantic-validated plan. The graph follows fixed edges through claim, rate-card, policy, coverage, and document specialists; each runs only if selected. The data operations and graph order are deterministic. The LLM's plan and final wording can still vary; there is no model-directed tool loop. Repair totals are explicitly indicative.

## Review workflow and persistence

`assessment.py` implements assessment, deterministic coverage, evidence, estimate, and a human-review interrupt. FastAPI resumes the same checkpoint with reviewer input. `MemorySaver` checkpoints are process-local; the SQLite review ledger persists local decisions. These are distinct from chat tool execution.

## Local startup

```bash
python -m scripts.ingest_claims_pack
python -m uvicorn knowledge_hub.api:app --host 127.0.0.1 --port 8001
python -m streamlit run scripts/streamlit_app.py
```

The API must be running before chat is submitted. It can use port 8000 or 8001; Streamlit defaults to `http://127.0.0.1:8001`. For port 8000, launch Streamlit with `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000`. The Gemini API key is needed for PDF embeddings and non-greeting chat responses.
