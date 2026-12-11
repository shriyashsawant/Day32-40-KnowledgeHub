# Architecture and data flow

## Components

| Component | Responsibility |
|---|---|
| `loaders.py`, `chunking.py` | Load source files and preserve provenance metadata on every chunk |
| `scripts/ingest_claims_pack.py` | Ingest the 19 manifest-listed policy/SOP/history PDFs into `knowledgehub_claims` |
| `vector_store.py`, `retrieval.py` | Persist vectors and retrieve with dense, BM25, or hybrid RRF |
| `claims_service.py` | Read structured claims/policy/rule JSON and search the indexed PDF corpus |
| `chat_graph.py` | Bind five typed tools to Gemini and execute validated tool calls in LangGraph |
| `api.py` | Host chat and review endpoints; invoke the graph and return citations |
| `scripts/streamlit_app.py` | Browser UI; sends chat requests to FastAPI |
| `assessment.py`, `reliability.py` | Preliminary claim assessment, human-review pause, and local audit ledger |

## Chat request flow

```mermaid
flowchart LR
  U[Streamlit chat] --> API[FastAPI POST /chat]
  API --> LLM[Gemini: understand request and extract fields]
  LLM -->|PDF question| RAG[document_retrieval]
  LLM -->|claim facts| CLAIM[claim_lookup]
  LLM -->|repair cost| RATE[rate_card_estimate]
  LLM -->|policy record| POLICY[policy_lookup]
  LLM -->|coverage| COVER[coverage_check]
  RAG --> CHROMA[Chroma: dense + BM25 + RRF]
  CLAIM --> JSON[Claims JSON]
  RATE --> JSON
  RATE --> CARD[Rate-card JSON]
  POLICY --> JSON2[Policy JSON]
  COVER --> JSON3[Claims + policy + rules JSON]
  CHROMA --> TOOLS[Validated tool executor]
  JSON --> TOOLS
  JSON2 --> TOOLS
  JSON3 --> TOOLS
  CARD --> TOOLS
  TOOLS --> LLM
  LLM --> ANSWER[Grounded answer and citations]
  ANSWER --> API --> U
```

There is no keyword-based task router. Gemini receives the complete request and five typed tools (`claim_lookup`, `rate_card_estimate`, `policy_lookup`, `coverage_check`, `document_retrieval`) and selects one or more. The executor validates tool names against the fixed tool set, invokes Python functions, and returns results to the model. Tools read PDFs through Chroma or structured JSON directly; JSON is not embedded into Chroma.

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
