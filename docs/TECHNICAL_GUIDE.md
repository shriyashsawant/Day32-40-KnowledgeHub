# KnowledgeHub technical guide

## Runtime architecture

Streamlit is a thin browser client. It posts chat turns to FastAPI `/chat`; FastAPI invokes a supervisor/worker LangGraph in `src/knowledge_hub/api/chat_graph.py`. The supervisor extracts and validates one typed intent plan. It dispatches only selected workers in a fixed order; each worker is a LangChain `create_agent` with one scoped tool and a one-call limit. A writer produces the answer from the collected results.

```mermaid
flowchart LR
  UI[Streamlit] --> API[FastAPI]
  API --> SUP[Supervisor extracts + validates intent]
  SUP -->|selected worker, fixed priority| CLAIM[Claim worker agent]
  SUP -->|next selected worker| RATE[Rate-card worker agent]
  SUP -->|next selected worker| POLICY[Policy worker agent]
  SUP -->|next selected worker| COVER[Coverage worker agent]
  SUP -->|next selected worker| DOC[Document worker agent]
  CLAIM -->|result| SUP
  RATE -->|result| SUP
  POLICY -->|result| SUP
  COVER -->|result| SUP
  DOC -->|result| SUP
  SUP -->|no workers left| STATE[Validated tool results]
  STATE --> WRITE[Writer agent]
  WRITE --> API
  API --> UI
```

The API has no authentication and is intended only for local synthetic-data training. Role values sent by the browser are not a production identity boundary.

## Data and ingestion

Run `python -m scripts.ingest_claims_pack` to ingest the PDF originals listed by the dataset manifest. Text mirrors are not duplicated. Chunking preserves page metadata on every chunk.

The ingestion rebuilds only the `knowledgehub_claims` Chroma collection, reopens it, and verifies retrieval. The local build produced 19 source PDFs/pages and 31 chunks. Re-run ingestion when source PDFs or metadata change.

Structured JSON is intentionally **not embedded**:

- `claims.json` and `policies.json` are read for authoritative record details.
- Customer submissions and officer-registered claims are stored separately in `data/knowledgehub_intake.sqlite`; registration adapts a row to the existing assessment claim shape without editing seed JSON.
- `coverage_rules.json` drives deterministic coverage decisions.
- `rate_card.json` drives deterministic indicative estimates.
- workflow JSON provides fixtures for orchestration and tests.

These records remain inspectable and exact; vector similarity is not used for rule calculations.

## Retrieval and access filtering

The document tool uses dense Chroma similarity plus BM25 keyword search and Reciprocal Rank Fusion. There is no cross-encoder reranker. Role/source filters are applied before both dense and sparse candidate ranking. Historical claim passages are restricted to reviewer roles. Returned chunks preserve their document ID and page/section citation.

BM25 is built over the filtered chunk corpus per query in this learning implementation. Dense and sparse scores are not directly compared; RRF combines rank positions. The answer model receives the original user question and retrieved tool results, not arbitrary filesystem or database access.

## Structured tool flow

The supervisor returns a Pydantic-validated plan; Python normalizes IDs/labels, checks required fields, adds required claim-lookup dependencies, and fixes worker priority. Each selected worker is a LangChain `create_agent` backed by exactly one tool. Its tool inputs are bound to the validated plan, and middleware limits it to one tool call. LangGraph returns control to the supervisor after every worker and stops when the validated queue is empty. Thus orchestration and data operations are predictable, although model intent extraction and final wording can still vary. Repair totals are explicitly indicative.

## Review workflow and persistence

`src/knowledge_hub/claims/assessment.py` implements assessment, deterministic coverage, evidence, estimate, and a human-review interrupt. FastAPI resumes the same checkpoint with reviewer input. `MemorySaver` checkpoints are process-local; the SQLite review ledger persists local decisions. These are distinct from chat tool execution.

Customer intake is a separate Streamlit form. Officers see a policy/evidence pre-check, then manually register a claim or hold it for information. A registered row is returned by `knowledge_hub.data.claims_data.get_claim()`, so the existing assessment route can process it like a seeded claim. Intake rows persist in SQLite; assessment checkpoints are still process-local.

## Local startup

```bash
python -m scripts.ingest_claims_pack
python -m uvicorn knowledge_hub.api.api:app --host 127.0.0.1 --port 8001
python -m streamlit run scripts/streamlit_app.py
```

The API must be running before chat is submitted. It can use port 8000 or 8001; Streamlit defaults to `http://127.0.0.1:8001`. For port 8000, launch Streamlit with `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000`. The Gemini API key is needed for PDF embeddings and non-greeting chat responses.
