# Architecture and data flow

## Components

| Component | Responsibility |
|---|---|
| `loaders.py`, `chunking.py` | Load source files and preserve provenance metadata on every chunk |
| `scripts/ingest_claims_pack.py` | Ingest the 19 manifest-listed policy/SOP/history PDFs into `knowledgehub_claims` |
| `vector_store.py`, `retrieval.py` | Persist vectors and retrieve with dense, BM25, or hybrid RRF |
| `claims_service.py` | Read structured claims/policy/rule JSON and search the indexed PDF corpus |
| `chat_graph.py` | Run a planner, five deterministic specialist agents, and a writer on fixed LangGraph edges |
| `api.py` | Host chat and review endpoints; invoke the graph and return citations |
| `scripts/streamlit_app.py` | Browser UI; sends chat requests to FastAPI |
| `assessment.py`, `reliability.py` | Preliminary claim assessment, human-review pause, and local audit ledger |

## Chat request flow

```mermaid
flowchart LR
  U[Streamlit chat] --> API[FastAPI POST /chat]
  API --> SUP[Supervisor: extract + validate intent]
  SUP -->|selected in fixed priority| CLAIM[Claim worker agent]
  SUP --> RATE[Rate-card worker agent]
  SUP --> POLICY[Policy worker agent]
  SUP --> COVER[Coverage worker agent]
  SUP --> RAG[Document worker agent]
  CLAIM -->|tool result| SUP
  RATE -->|tool result| SUP
  POLICY -->|tool result| SUP
  COVER -->|tool result| SUP
  RAG -->|tool result| SUP
  CLAIM --> JSON[Claims JSON]
  RATE --> CARD[Rate-card JSON]
  POLICY --> JSON2[Policy JSON]
  COVER --> JSON3[Claims + policy + rules JSON]
  RAG --> CHROMA[Chroma: dense + BM25 + RRF]
  JSON --> STATE[Validated tool results]
  CARD --> STATE
  JSON2 --> STATE
  JSON3 --> STATE
  CHROMA --> STATE
  SUP -->|queue empty| STATE
  STATE --> WRITE[Writer: grounded answer and citations]
  WRITE --> API
  WRITE --> API --> U
```

There is no keyword-based task router. A supervisor extracts and validates one typed request; LangGraph dispatches selected worker agents in a fixed order and returns to the supervisor after each one. Each LangChain `create_agent` worker has one scoped tool and a one-call limit. The writer summarizes their results. Tool invocation is handled inside the worker agent; JSON is read directly and PDFs through Chroma, not by embedding JSON.

## PDF ingestion and metadata

`scripts/ingest_claims_pack.py` reads the PDF paths from `metadata/document_metadata.json`; the `.txt` mirrors are deliberately not ingested. Each PDF page receives `document_id`, `source_type`, `title`, `version`, `department`, `access_level`, `source_group`, stable `source_id`, `page_number`, and `section`. Recursive chunking copies metadata to every chunk. The command replaces only `knowledgehub_claims`, persists the vectors, reopens the collection, and performs a verification search.

The claims search helper restricts `source_type` to policy/SOP for customers and claims officers, and adds historical-claim documents for `claims_reviewer` before retrieval/ranking. Although ingestion also attaches `access_level` and `source_group`, the claims search path does not currently use those fields. The three-persona selector is not authentication, and hiding pages in the UI is not server-side authorization. This is demo role-based document filtering, not secure end-to-end RBAC. See [Project, data, roles, and access](project_roles_data_and_access.md) for the actual mapping and limitations. Do not expose the API publicly.

## Data boundaries

- **Vector database:** 6 policy PDFs, 5 SOP PDFs, and 8 historical-claim PDFs.
- **Structured JSON tools:** claim/policy records, coverage rules, repair-rate card, and workflow fixtures.
- **Not ingested:** PDF text mirrors, evaluation fixtures, and structured JSON.
- **No MCP and no cross-encoder reranking.**

## Claims review

The assessment graph loads one JSON claim, checks deterministic coverage, retrieves cited policy/SOP evidence, calculates an indicative estimate, prepares a preliminary report, and pauses for human review. FastAPI exposes the assessment and resume endpoints; SQLite stores review decisions, while the graph checkpoint is process-local.
