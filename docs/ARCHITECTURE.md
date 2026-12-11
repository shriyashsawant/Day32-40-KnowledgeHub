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
  API --> PLAN[Planner: extract typed request]
  PLAN --> CLAIM[Claim specialist]
  CLAIM --> RATE[Rate-card specialist]
  RATE --> POLICY[Policy specialist]
  POLICY --> COVER[Coverage specialist]
  COVER --> RAG[Document-retrieval specialist]
  CLAIM --> JSON[Claims JSON]
  RATE --> CARD[Rate-card JSON]
  POLICY --> JSON2[Policy JSON]
  COVER --> JSON3[Claims + policy + rules JSON]
  RAG --> CHROMA[Chroma: dense + BM25 + RRF]
  JSON --> STATE[Shared LangGraph state]
  CARD --> STATE
  JSON2 --> STATE
  JSON3 --> STATE
  CHROMA --> STATE
  STATE --> WRITE[Writer: grounded answer and citations]
  WRITE --> API
  ANSWER --> API --> U
```

There is no keyword-based task router or ReAct loop. A planner extracts one typed request; LangGraph then traverses the five specialist nodes in a fixed order. Unselected specialists do nothing. The writer summarizes their results. Tools read PDFs through Chroma or structured JSON directly; JSON is not embedded into Chroma.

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
