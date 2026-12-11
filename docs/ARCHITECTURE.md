# Architecture and data flow

## Components

| Component | Responsibility |
|---|---|
| `loaders.py`, `chunking.py` | Load source files and preserve provenance metadata on every chunk |
| `scripts/ingest_claims_pack.py` | Ingest the 19 manifest-listed policy/SOP/history PDFs into `knowledgehub_claims` |
| `vector_store.py`, `retrieval.py` | Persist vectors and retrieve with dense, BM25, or hybrid RRF |
| `claims_service.py` | Read structured claims/policy/rule JSON and search the indexed PDF corpus |
| `chat_graph.py` | Route requests, bind allowed tools to Gemini, execute validated tool calls in LangGraph |
| `api.py` | Host chat and review endpoints; invoke the graph and return citations |
| `scripts/streamlit_app.py` | Browser UI; sends chat requests to FastAPI |
| `assessment.py`, `reliability.py` | Preliminary claim assessment, human-review pause, and local audit ledger |

## Chat request flow

```mermaid
flowchart LR
  U[Streamlit chat] --> API[FastAPI POST /chat]
  API --> R[LangGraph route function]
  R -->|greeting| G[Direct response]
  R -->|document question| A[Gemini bound to knowledge_search]
  R -->|claim question| C[Gemini bound to JSON claim tools]
  R -->|repair question| E[Gemini bound to JSON estimate tool]
  A --> D[Chroma: dense + BM25 + RRF]
  C --> J[Structured JSON files]
  E --> J
  D --> T[Validated tool executor]
  J --> T
  T --> A
  T --> F[Grounded final answer and citations]
  G --> API
  F --> API
  API --> U
```

The router chooses a task before tool binding. The model only receives tools allowed for that route. The graph conditionally executes tool requests, validates tool names against the route, and returns tool results to the model. JSON remains structured JSON; it is not embedded into Chroma.

## PDF ingestion and metadata

`scripts/ingest_claims_pack.py` reads the PDF paths from `metadata/document_metadata.json`; the `.txt` mirrors are deliberately not ingested. Each PDF page receives `document_id`, `source_type`, `title`, `version`, `department`, `access_level`, `source_group`, stable `source_id`, `page_number`, and `section`. Recursive chunking copies metadata to every chunk. The command replaces only `knowledgehub_claims`, persists the vectors, reopens the collection, and performs a verification search.

The claims search helper restricts `source_type` to policy/SOP for `claims_officer` and adds historical-claim documents for reviewer-capable role strings before retrieval/ranking. Although ingestion also attaches `access_level` and `source_group`, the claims search path does not currently use those fields. The Streamlit role selector is not authentication, the UI's displayed group list is not sent as the authorization decision, and several API/UI actions are not role-gated. This is demo role-based document filtering, not secure end-to-end RBAC. See [Project, data, roles, and access](project_roles_data_and_access.md) for the actual mapping and limitations. Do not expose the API publicly.

## Data boundaries

- **Vector database:** 6 policy PDFs, 5 SOP PDFs, and 8 historical-claim PDFs.
- **Structured JSON tools:** claim/policy records, coverage rules, repair-rate card, and workflow fixtures.
- **Not ingested:** PDF text mirrors, evaluation fixtures, and structured JSON.
- **No MCP and no cross-encoder reranking.**

## Claims review

The assessment graph loads one JSON claim, checks deterministic coverage, retrieves cited policy/SOP evidence, calculates an indicative estimate, prepares a preliminary report, and pauses for human review. FastAPI exposes the assessment and resume endpoints; SQLite stores review decisions, while the graph checkpoint is process-local.
