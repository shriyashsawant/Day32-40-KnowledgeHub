# KnowledgeHub technical guide

## Runtime architecture

Streamlit is a thin browser client. It posts chat turns to FastAPI `/chat`; FastAPI invokes a LangGraph graph in `src/knowledge_hub/chat_graph.py`. The graph routes greetings directly and routes document, claim, and repair questions to route-specific tool sets. Gemini is bound to those typed tools. Conditional graph edges execute tool calls through an allowlisted executor and return results to the model for a grounded answer.

```mermaid
flowchart LR
  UI[Streamlit] --> API[FastAPI]
  API --> ROUTE[LangGraph route function]
  ROUTE -->|document| LLM[Gemini with bound tools]
  ROUTE -->|claim or coverage| LLM
  ROUTE -->|repair estimate| LLM
  LLM -->|knowledge_search| RET[Chroma dense + BM25 + RRF]
  LLM -->|claim / coverage / estimate| JSON[Structured JSON tools]
  RET --> EXEC[Route-validated tool executor]
  JSON --> EXEC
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

The route function selects one of greeting, document, claim/coverage, or estimate routes. `chat_graph.py` binds the corresponding Pydantic-validated tools to Gemini. Model tool calls are checked against the selected route before the Python functions execute. Claim lookups and coverage checks are deterministic; repair totals come from the JSON rate card and are explicitly indicative. The sample data does not identify an assigned contractor, so the tool reports that absence.

## Review workflow and persistence

`day40_release.py` implements assessment, deterministic coverage, evidence, estimate, and a human-review interrupt. FastAPI resumes the same checkpoint with reviewer input. `MemorySaver` checkpoints are process-local; the SQLite review ledger persists local decisions. These are distinct from chat tool execution.

## Local startup

```bash
python -m scripts.ingest_claims_pack
python -m uvicorn knowledge_hub.day40_api:app --host 127.0.0.1 --port 8001
python -m streamlit run scripts/day40_streamlit_app.py
```

The API must be running before chat is submitted. It can use port 8000 or 8001; Streamlit defaults to `http://127.0.0.1:8001`. For port 8000, launch Streamlit with `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000`. The Gemini API key is needed for PDF embeddings and non-greeting chat responses.
