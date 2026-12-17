# KnowledgeHub architecture and end-to-end data flow

This document describes the current implementation: source files and customer input flow through Streamlit, FastAPI, a single tool-calling chat agent, deterministic claim services, retrieval, and local persistence.

KnowledgeHub is a local training application over fictional data. The demo customer selector scopes demo records, but it is not authentication. Do not expose the API publicly or use this application with real customer information.

## 1. System at a glance

KnowledgeHub has two related paths:

1. **Knowledge/chat path:** a question and session ID from Streamlit are sent to FastAPI. One LangGraph agent calls bound tools as needed; deterministic functions perform retrieval/lookups and the agent writes a cited answer.
2. **Claim workflow path:** a customer request is persisted, manually screened by a claims officer, registered as a claim, assessed and paused for a reviewer decision. In the main Streamlit UI, the review page invokes and resumes the assessment graph directly.

Both paths use the same local synthetic source pack. Chat and assessment are separate LangGraph workflows; chat uses SQLite conversation context and assessment uses a durable interrupt/resume checkpoint.

```mermaid
flowchart LR
    subgraph UI["Streamlit application"]
      Customer["Customer\nselect demo ID"]
      Officer["Claims Officer"]
      Reviewer["Claims Reviewer"]
      Chat["Chat page"]
      File["File a claim form"]
      Intake["Claim intake queue"]
      Review["Review / History"]
      UIAssessment["Assessment graph\nmain UI path"]
    end

    subgraph API["FastAPI process"]
      ChatRoute["POST /chat"]
      ChatFlow["Agent ↔ ToolNode"]
      OptionalAPIReview["Optional assessment/review routes"]
    end

    APIAssessment["Assessment graph\noptional API path"]
    IntakeDB[("knowledgehub_intake.sqlite")]
    ReviewDB[("knowledgehub_reviews.sqlite")]
    ClaimsJSON["Structured synthetic JSON"]
    Chroma[("Persistent Chroma collection")]

    Customer --> Chat
    Customer --> File
    Officer --> Chat
    Officer --> Intake
    Reviewer --> Chat
    Reviewer --> Review
    Chat --> ChatRoute --> ChatFlow
    ChatFlow --> ClaimsJSON
    ChatFlow --> Chroma
    File --> IntakeDB
    Intake --> IntakeDB
    IntakeDB -->|registered claim adapter| UIAssessment
    Review --> UIAssessment
    UIAssessment --> ClaimsJSON
    UIAssessment --> Chroma
    UIAssessment --> ReviewDB
    OptionalAPIReview --> APIAssessment
    APIAssessment --> ClaimsJSON
    APIAssessment --> Chroma
    APIAssessment --> ReviewDB
    ChatFlow --> ChatDB[("knowledgehub_chat.sqlite")]
    UIAssessment --> CheckpointDB[("knowledgehub_checkpoints.sqlite")]
    APIAssessment --> CheckpointDB
```

## 2. Runtime components and source map

| Component | Responsibility |
|---|---|
| `scripts/streamlit_app.py` | Sidebar role/demo-user selection, pages, chat-session storage, claim forms, officer intake, reviewer UI |
| `src/knowledge_hub/api/api.py` | FastAPI request validation, chat/assessment/review/audit routes, SQLite-checkpointed assessment graph |
| `src/knowledge_hub/api/chat.py` | Intent extraction/validation, direct deterministic tool dispatch, answer writing and citations |
| `src/knowledge_hub/data/chat_history.py` | SQLite chat transcript, session context, and rolling summaries |
| `src/knowledge_hub/claims/checkpoints.py` | Shared SQLite LangGraph checkpoint saver |
| `src/knowledge_hub/claims/claims_service.py` | Structured claim lookup, deterministic policy coverage, indexed document search and offline PDF fallback |
| `src/knowledge_hub/claims/assessment.py` | Claim assessment graph, report creation, review interrupt, graph resume |
| `src/knowledge_hub/data/claims_data.py` | Read-only JSON access and adapters that combine seed claims with registered claims |
| `src/knowledge_hub/data/claim_intake.py` | Customer submissions, evidence checks, ownership, officer registration and SQLite persistence |
| `src/knowledge_hub/retrieve/retrieval.py` | Dense retrieval, BM25 retrieval and Reciprocal Rank Fusion |
| `src/knowledge_hub/retrieve/metadata.py` | Exact metadata filter construction and optional fail-closed source-group filter |
| `src/knowledge_hub/retrieve/reliability.py` | Progress events, idempotent review requests and append-only review decisions |
| `src/knowledge_hub/ingest/` | PDF/text loading, chunking, embedding and persistent Chroma helpers |
| `src/knowledge_hub/config/settings.py` | Project paths, model names, Chroma settings and chunk settings from environment |

### External/local services

- **Gemini API:** embeddings during indexing and semantic search, plus tool calling and answer writing for fallback chat.
- **Chroma:** local persistent vector collection `knowledgehub_claims` for the synthetic document corpus.
- **SQLite:** local intake, chat-session/message/summary, assessment checkpoints, review-request and review-decision records.
- **Filesystem JSON/PDF:** bundled fictional claims/policies/rules/rate card and source PDFs.

## 3. Startup and configuration

`src/knowledge_hub/config/settings.py` resolves the project root relative to the source tree, loads an optional root `.env`, and reads:

| Setting | Default / purpose |
|---|---|
| `GOOGLE_API_KEY` | Credential used by Gemini clients; do not commit it |
| `CHAT_MODEL` | `gemini-3.5-flash-lite` |
| `EMBEDDING_MODEL` | `gemini-embedding-001` |
| `CHROMA_PATH` | `data/chroma` |
| `CHROMA_COLLECTION` | General default collection name; claims ingestion explicitly uses `knowledgehub_claims` |
| `CHUNKING_STRATEGY` | `recursive` |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `700` / `100` defaults |
| `KNOWLEDGEHUB_API_URL` | Streamlit’s API address; defaults to `http://127.0.0.1:8001` |

Start from the repository root:

```bash
python -m pip install -e .
python -m scripts.ingest_claims_pack
```

Run the API and Streamlit in separate terminals:

```bash
python -m uvicorn knowledge_hub.api.api:app --host 127.0.0.1 --port 8001
python -m streamlit run scripts/streamlit_app.py
```

The API and Streamlit assessment paths use the SQLite checkpointer at `data/knowledgehub_checkpoints.sqlite`; paused workflows can resume after process restarts using the same execution ID. Chroma and other SQLite records persist independently.

## 4. Document ingestion: source to Chroma

The integrated ingestion entry point is `scripts/ingest_claims_pack.py`.

```mermaid
flowchart TD
    Manifest["data/.../metadata/document_metadata.json"]
    PDFs["Manifest-listed PDF originals"]
    Loader["load_one_file()\nPDF pages + page metadata"]
    Attach["Attach manifest metadata\nIDs, type, title, version, access"]
    Split["recursive_chunks()\n700 chars / 100 overlap"]
    Embed["Gemini embedding model"]
    Store[("Chroma: knowledgehub_claims")]
    Verify["Reopen collection\nverification similarity search"]

    Manifest --> PDFs --> Loader --> Attach --> Split --> Embed --> Store --> Verify
```

The manifest identifies the source PDFs. The ingestion script loads each PDF page, attaches stable source metadata (including document ID, source type, title, version, department, access level, source group and dates when supplied), then assigns a stable source ID and section/page. Recursive splitting copies page metadata onto each chunk. The script replaces the contents of the dedicated `knowledgehub_claims` collection, writes chunk IDs scoped by document, reopens the collection and runs a verification query.

The bundled `.txt` mirrors and structured JSON are not embedded by this entry point. JSON remains available for exact deterministic lookups. The index contains policy, SOP and historical-claim document types. Index creation requires the embedding provider and configured key.

## 5. Retrieval: question to cited passages

`search_claim_documents()` in `claims/claims_service.py` validates role, query and result count, then determines permitted `source_type` values:

- Customer and claims officer: `policy`, `sop`.
- Claims reviewer: `policy`, `sop`, `historical_claim`.

The current claims-service search filters on `source_type`. Although documents also carry `source_group` and `access_level`, those fields are not used as an authorization boundary by this function.

```mermaid
flowchart LR
    Q["Original query"] --> Filter["Filter corpus by allowed source_type"]
    Filter --> Dense["Chroma dense search"]
    Filter --> BM25["BM25 over matching stored chunks"]
    Dense --> RRF["Reciprocal Rank Fusion\nrank-based merge + deduplication"]
    BM25 --> RRF
    RRF --> Limit["Top-k passages"]
    Limit --> Cite["Return text, document_id,\nsource_type, section"]
```

The retriever embeds the original query for dense search and separately tokenizes it for BM25. It combines ranked lists with RRF rather than comparing incomparable raw vector and keyword scores. Results are deduplicated by source/page/text, limited, and returned with provenance fields used by the answer and citation logic. No cross-encoder reranker is in the current path.

If the Chroma collection is empty during assessment, assessment has a lexical PDF fallback for policy/SOP evidence. This fallback is not the normal interactive chat retriever.

## 6. Chat agent, context, and tools

### Request boundary

Streamlit calls `POST /chat` with a question, role, session ID, and (for customer chat) selected demo `customer_id`. FastAPI validates the request and calls `answer_chat()`. The API has no authenticated identity provider; role and customer ID are caller-provided demo context.

### Agent state/context

| Field | Meaning |
|---|---|
| `messages` | User, assistant, and tool messages; `add_messages` reducer appends updates |
| `role` | `customer`, `claims_officer` or `claims_reviewer`; determines source-type filtering and customer-data scoping |
| `customer_id` | Selected customer demo ID; used to scope customer claim/policy records |
| `session_id` | Identifies SQLite chat history and rolling summary |
| Tool calls/results | LangChain tool-call messages and corresponding `ToolMessage` entries in `messages` |

The full transcript is retained in SQLite. The summary and latest 20 messages are passed as context; a summary is refreshed after 20 unsummarized messages.

### Agent/tool loop

```mermaid
flowchart TD
    Question["Question + context"] --> Agent["LLM bound to tools"]
    Agent -->|tool call| ToolNode["LangGraph ToolNode"]
    ToolNode --> Data["JSON / SQLite / policy PDFs"]
    Data -->|ToolMessage via add_messages| Agent
    Agent -->|final answer| End((Response + citations))
```

The graph loops between one agent node and one `ToolNode`; it has no separate supervisor or nested worker agents. An all-claims request lists role-available synthetic claims; a customer “my claims” request is scoped to registered claims for the selected demo customer ID.

### Bound tools and data scope

The model chooses among typed tools bound to the agent. Tool functions validate IDs, enforce demo-customer claim/policy scope, call deterministic services, and return structured results. General damage-coverage questions use policy-document retrieval; deterministic claim coverage uses an identified claim.

| Tool | Data source and operation | Tool result |
|---|---|---|
| `search_policy_documents` | Role-filtered policy/SOP/history search through Chroma hybrid retrieval. | Cited passage records |
| `lookup_claims` | Seed JSON plus registered claims; exact ID/damage type or role-visible list. Customer sees only own registered claims. | `{ok, claims}` |
| `lookup_policy` | Exact policy record; customer policy lookup checks selected demo-customer ownership. | Policy record or safe no-match |
| `check_claim_coverage` | Deterministic period/rule checks for an identified claim. | Claim plus coverage result |
| `estimate_repair_cost` | Deterministic `calculate_estimate()` using the rate card; severity defaults to moderate. | Estimate or missing vehicle type |

Coverage checks are deterministic training rules, not final insurance decisions. Estimates are indicative only.

### Agent response and citations

The agent receives the original question, recent context, selected role, and tool results. It is instructed not to invent facts or citations. General coverage explanations are grounded in retrieved policy wording and distinguished from claim-specific decisions. Sources are deduplicated and appended when needed.

The API returns `answer`, `route`, and `sources`; Streamlit displays the answer and source list. User and assistant messages are saved locally under the session ID in the chat SQLite database.

## 7. Customer intake and officer registration

The customer form is independent of chat. It collects policy number, incident date, vehicle, damage type, reported severity, description, amount claimed and evidence marked available. `submit_claim()` validates those fields, calculates checklist gaps, then inserts a `claim_submissions` row in `data/knowledgehub_intake.sqlite`. A resubmission updates the same row only when it is waiting for more information and belongs to the selected demo customer.

The SQLite row contains submission ID/time, customer ID, policy and incident fields, description, claimed amount, evidence-present/missing JSON, status, officer note and eventual claim ID. Typical states are:

```text
submitted -> needs_information -> submitted -> registered
```

The officer queue sees pending submissions. The UI shows the selected policy’s sample coverage result and evidence checklist. The officer must enter a note; registration is blocked while required evidence is missing. Choosing hold records an officer note and moves the submission to `needs_information`.

Registration assigns the next available `CLM-####` without modifying bundled `claims.json`. `claims_data.get_claim()` and `get_all_claims()` adapt registered SQLite rows to the same claim shape as seed JSON. This lets downstream assessment reuse the same claim-loading function.

**Ownership boundary:** customer-facing claim/policy chat lookups and customer resubmission lists use the selected demo customer ID. Officer queue and reviewer functions operate across records. Existing intake rows without an owner after schema migration are labeled `unassigned` and are not shown in a customer-scoped lookup. These are application-level demo filters only; the user selector is not authentication.

## 8. Assessment and human-review graph

Assessment is a separate LangGraph compiled in `claims/assessment.py`. The API and Streamlit review page use the shared SQLite `SqliteSaver` at `data/knowledgehub_checkpoints.sqlite`; the same execution ID resumes a paused workflow after process restarts.

### Assessment state

| Field | Produced by |
|---|---|
| `claim_id`, `execution_id` | Assessment request |
| `claim` | `load_claim` from structured claim service |
| `policy_result` | `check_policy` from deterministic coverage rules |
| `evidence` | `retrieve_evidence` from filtered corpus or offline fallback |
| `estimate` | `calculate_estimate` from rate-card JSON |
| `report`, `review_request` | `prepare_report` |
| `reviewer_input` | Value supplied to LangGraph `interrupt()` on resume |
| `reviewer_decision`, `audit` | `apply_human_decision` and SQLite review ledger |
| `status`, `events` | Each stage; events use a fixed safe event vocabulary |

### Node-by-node flow

```mermaid
flowchart TD
    S((START)) --> Load["load_claim\nseed JSON or registered SQLite claim"]
    Load --> Found{"claim found?"}
    Found -->|no| Stop((END: failed))
    Found -->|yes| Policy["check_policy\npolicy period + coverage rules"]
    Policy --> Evidence["retrieve_evidence\npolicy/SOP passages"]
    Evidence --> Estimate["calculate_estimate\nrate card"]
    Estimate --> Report["prepare_report\nroute + citations + idempotent request"]
    Report --> Pause["await_human_review\nLangGraph interrupt/checkpoint"]
    Pause -->|resume with reviewer input| Decision["apply_human_decision\nvalidate + append audit decision"]
    Decision --> Finish((END))
```

1. `load_claim` looks up one claim; unknown IDs take a controlled failed path.
2. `check_policy` applies deterministic dates, policy type and exclusions.
3. `retrieve_evidence` searches policy/SOP passages as a claims officer; if the Chroma index is empty, it falls back to local synthetic PDFs.
4. `calculate_estimate` applies parts, labour, severity multiplier and tax from the rate card.
5. `prepare_report` uses fixed routing rules to set a preliminary recommendation, includes coverage, evidence gaps, estimate and citations, then creates an idempotent review request. The recommendation is `preliminary_only`, not a decision.
6. `await_human_review` interrupts with a compact review package and accepted decision names. LangGraph checkpoints state under the execution thread.
7. FastAPI verifies the review ID matches that paused thread, validates branch-specific fields, and invokes `Command(resume=...)`.
8. `apply_human_decision` records a decision and audit event. `approve`, `override`, and `request_more_information` map to statuses; none means settlement/payment authorization.

The optional preliminary assessment endpoint is `POST /claims/{claim_id}/preliminary-assessment`; its decision endpoint is `POST /reviews/{review_id}/decision`. The main Streamlit UI resumes its graph with `Command(resume=...)`. Review-request/decision audit rows persist in `knowledgehub_reviews.sqlite`; graph checkpoints persist separately in `knowledgehub_checkpoints.sqlite`.

## 9. Persistence and data ownership

| Store | Data | Lifetime / source of truth |
|---|---|---|
| `data/KnowledgeHub_Synthetic_Data_Pack/structured_data/*.json` | Seed claims, policies, rules, rate card and fixtures | Bundled read-only fictional source data |
| `data/KnowledgeHub_Synthetic_Data_Pack/metadata/document_metadata.json` and PDFs | Document manifest and originals | Bundled source corpus |
| `data/chroma/` | Embedded chunks and Chroma metadata | Local persistent search index; rebuildable from PDFs |
| `data/knowledgehub_intake.sqlite` | Customer submissions, ownership, officer status/note, registered claim IDs | Local persistent application data |
| `data/knowledgehub_reviews.sqlite` | Idempotent review requests and append-only human decisions | Local audit data |
| `data/knowledgehub_chat.sqlite` | Session-to-demo-user mapping, full transcript, rolling summary and summary cursor | Local chat history/context |
| `data/knowledgehub_checkpoints.sqlite` | Paused assessment graph state | Persistent SQLite checkpoint store |

Seed JSON is not edited when a customer claim is registered. The registered row is adapted at read time.

## 10. HTTP boundaries and errors

| Endpoint | Data flow |
|---|---|
| `GET /health` | Reports process/data/index availability without model calls |
| `POST /knowledge/search` | Role-filtered document search; returns evidence snippets |
| `POST /chat` | Validates question/role/customer/session ID, invokes the tool-calling agent and returns answer/sources |
| `POST /claims/{claim_id}/preliminary-assessment` | Invokes assessment graph until failure or reviewer interrupt |
| `POST /reviews/{review_id}/decision` | Validates paused thread and decision, resumes graph, returns status/audit |
| `GET /cases/{claim_id}/audit` | Returns persisted review request and decision history for a claim |

FastAPI maps validation errors to 422, permissions to 403, unavailable services to 503 and unknown claims/reviews to 404 where handled. Streamlit catches request errors and displays a user-facing message. The API has no authentication or server-verified role/customer identity.

## 11. Security and operational limits

- The sidebar role and customer ID are selectable demo values. A caller can forge API requests or choose another demo ID. They are not proof of identity.
- Customer data filtering in the UI/chat reduces accidental cross-demo display; it does not replace server-side authentication/authorization for production.
- The review history endpoint and reviewer surfaces are demo-wide; case-level authorization is not implemented.
- The API should bind to localhost for this training workflow. Do not expose it publicly.
- Only synthetic data belongs in this repository/runtime. Do not enter real names, contact details or claims.
- Gemini outputs can be wrong. Deterministic policy/rate-card tools constrain calculations but do not determine real coverage or settlement.
- SQLite files and Chroma are local stores, not a multi-user production persistence architecture. Backups, retention and concurrency controls need production design.
- SQLite is suitable for this local demo; production multi-replica deployments need shared, production-grade stores.

## 12. Verification and source-linked tests

Run the offline suite:

```bash
python -m pytest -q
```

Relevant coverage is in `tests/test_chat_graph.py`, `tests/test_claim_intake.py`, `tests/test_assessment_api.py`, `tests/test_claims_service.py`, `tests/test_reliability.py` and `tests/test_streamlit_app.py`. A passing suite checks the local behavior; it does not validate Gemini quality or provide production security guarantees.
