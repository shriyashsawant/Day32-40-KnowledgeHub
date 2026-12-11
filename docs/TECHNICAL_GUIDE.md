# KnowledgeHub technical guide

## Runtime architecture

Streamlit is a thin browser client. It posts chat turns to FastAPI `/chat`; FastAPI invokes a LangGraph graph in `src/knowledge_hub/chat_graph.py`. Gemini interprets each complete request and chooses among five typed tools: claim lookup, rate-card estimate, policy lookup, coverage check, and PDF document retrieval. Conditional graph edges execute tool calls through a fixed allowlisted executor and return results to the model for a grounded answer.

```mermaid
flowchart LR
  UI[Streamlit] --> API[FastAPI]
  API --> LLM[Gemini interprets question and extracts fields]
  LLM -->|document_retrieval| RET[Chroma dense + BM25 + RRF]
  LLM -->|claim_lookup| CLAIM[Claims JSON]
  LLM -->|rate_card_estimate| RATE[Rate-card JSON]
  LLM -->|policy_lookup| POLICY[Policy JSON]
  LLM -->|coverage_check| COVER[Coverage rules JSON]
  RET --> EXEC[Fixed allowlisted tool executor]
  CLAIM --> EXEC
  RATE --> EXEC
  POLICY --> EXEC
  COVER --> EXEC
  EXEC --> LLM
  LLM --> API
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

There is no keyword route function. `chat_graph.py` binds all five Pydantic-validated tools to Gemini; the model chooses tools and extracts arguments from the user request. Python validates tool names and schemas before execution. The JSON lookups and coverage/rate calculations are deterministic; repair totals are explicitly indicative.

## Review workflow and persistence

`assessment.py` implements assessment, deterministic coverage, evidence, estimate, and a human-review interrupt. FastAPI resumes the same checkpoint with reviewer input. `MemorySaver` checkpoints are process-local; the SQLite review ledger persists local decisions. These are distinct from chat tool execution.

## Local startup

```bash
python -m scripts.ingest_claims_pack
python -m uvicorn knowledge_hub.api:app --host 127.0.0.1 --port 8001
python -m streamlit run scripts/streamlit_app.py
```

The API must be running before chat is submitted. It can use port 8000 or 8001; Streamlit defaults to `http://127.0.0.1:8001`. For port 8000, launch Streamlit with `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000`. The Gemini API key is needed for PDF embeddings and non-greeting chat responses.
