# KnowledgeHub architecture and end-to-end data flow

KnowledgeHub uses synthetic claims for training. The role selector does not authenticate users. Keep the API local and use fictional data only.

## 1. System at a glance

```mermaid
flowchart TD
    UI[Streamlit] --> Chat[FastAPI chat]
    Chat --> Agent[Gemini and LangGraph]
    Agent --> Python[Claim and policy tools]
    Agent --> Search[Hybrid document search]
    UI --> Intake[Customer intake and officer registration]
    Intake --> DB[(Shared SQLite)]
    UI --> Review[FastAPI assessment and decision routes]
    Review --> Graph[Assessment graph]
    Graph --> DB
    Graph --> Search
    Chat --> DB
```

## 2. Runtime components and source map

| Component | Responsibility |
|---|---|
| `frontend/app.py` | Sidebar, session setup and page selection |
| `frontend/ui/` | Chat, claims, intake, review, history and shared HTTP client |
| `backend/src/knowledge_hub/chat/prompt.py` | Gemini instructions |
| `backend/src/knowledge_hub/chat/graph.py` | Agent and tool nodes, conditional routing |
| `backend/src/knowledge_hub/chat/tools.py` | Tool descriptions and access scope |
| `backend/src/knowledge_hub/api/api.py` | FastAPI request validation, chat/assessment/review/audit routes, SQLite-checkpointed assessment graph |
| `backend/src/knowledge_hub/chat/chat.py` | Prepare messages, run Gemini and collect citations |
| `backend/src/knowledge_hub/data/chat_history.py` | Full SQL conversation history |
| `backend/src/knowledge_hub/claims/checkpoints.py` | Shared SQLite LangGraph checkpoint saver |
| `backend/src/knowledge_hub/claims/claims_service.py` | Claim lookup and policy rules |
| `backend/src/knowledge_hub/retrieve/search.py` | Indexed search and offline PDF fallback |
| `backend/src/knowledge_hub/claims/assessment.py` | Claim assessment graph, report creation, review interrupt, graph resume |
| `backend/src/knowledge_hub/data/claims_data.py` | Read-only JSON access and adapters that combine seed claims with registered claims |
| `backend/src/knowledge_hub/data/claim_intake.py` | Customer submissions, evidence checks, ownership, officer registration and SQLite persistence |
| `backend/src/knowledge_hub/retrieve/retrieval.py` | Dense retrieval, BM25 retrieval and Reciprocal Rank Fusion |
| `backend/src/knowledge_hub/retrieve/metadata.py` | Exact metadata filter construction and optional fail-closed source-group filter |
| `backend/src/knowledge_hub/retrieve/reliability.py` | Retrieval fallback and retry helpers |
| `backend/src/knowledge_hub/data/reviews.py` | Review requests and decision history |
| `backend/src/knowledge_hub/ingest/` | PDF/text loading, chunking, embedding and persistent Chroma helpers |
| `backend/src/knowledge_hub/config/settings.py` | Project paths, model names, Chroma settings and chunk settings from environment |

### External/local services

- **Gemini API:** embeddings during indexing and semantic search, plus tool calling and answer writing for fallback chat.
- **Chroma:** local persistent vector collection `knowledgehub_claims` for the synthetic document corpus.
- **SQLite:** local intake, chat sessions and messages, assessment checkpoints, review-request and review-decision records.
- **Filesystem JSON/PDF:** bundled fictional claims/policies/rules/rate card and source PDFs.

## 3. Startup and configuration

`backend/src/knowledge_hub/config/settings.py` resolves the project root relative to the source tree, loads an optional root `.env`, and reads:

| Setting | Default / purpose |
|---|---|
| `GOOGLE_API_KEY` | Credential used by Gemini clients; do not commit it |
| `CHAT_MODEL` | `gemini-3.5-flash-lite` |
| `EMBEDDING_MODEL` | `gemini-embedding-001` |
| `CHROMA_PATH` | `data/chroma` |
| `SQLITE_DB_PATH` | `data/knowledgehub.sqlite`; shared application and checkpoint database |
| `CHROMA_COLLECTION` | General default collection name; claims ingestion explicitly uses `knowledgehub_claims` |
| `CHUNKING_STRATEGY` | `recursive` |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `700` / `100` defaults |
| `KNOWLEDGEHUB_API_URL` | Streamlit’s API address; defaults to `http://127.0.0.1:8001` |

Start from the repository root:

```bash
python -m pip install -e .
python -m backend.scripts.ingest_claims_pack
```

Start both services with one command:

```bash
./run.sh
```

The launcher sets the backend/frontend import paths, starts FastAPI and Streamlit,
and stops both services when you press Ctrl+C.

The API handles all Streamlit assessment requests using the SQLite checkpointer in `data/knowledgehub.sqlite`; paused workflows can resume after process restarts using the same execution ID. Chroma persists independently.

## 4. Document ingestion: source to Chroma

The integrated ingestion entry point is `backend/scripts/ingest_claims_pack.py`.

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

`search_claim_documents()` in `retrieve/search.py` validates role, query and result count, then determines permitted `source_type` values:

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

Streamlit calls `POST /chat` with a question, role, session ID, and (for customer chat) selected demo `customer_id`. FastAPI validates the request and calls `chat_turn()`. The API has no authenticated identity provider; role and customer ID are caller-provided demo context.

[Gemini selects tools](guides/local_tool_routing.md) using the question, previous messages and tool descriptions.

### Agent state/context

| Field | Meaning |
|---|---|
| `messages` | User, assistant, and tool messages; `add_messages` reducer appends updates |
| `role` | `customer`, `claims_officer` or `claims_reviewer`; determines source-type filtering and customer-data scoping |
| `customer_id` | Selected customer demo ID; used to scope customer claim/policy records |
| `session_id` | Identifies SQLite conversation |
| Tool calls/results | LangChain tool-call messages and corresponding `ToolMessage` entries in `messages` |

The entire session is passed to Gemini on every turn. Long conversations can exceed the model context limit.

### Agent/tool loop

```mermaid
flowchart TD
    Question["Question + history"] --> Agent["LLM bound to tools"]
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

The agent receives the original question, conversation history, selected role, and tool results. It is instructed not to invent facts or citations. General coverage explanations are grounded in retrieved policy wording and distinguished from claim-specific decisions. Each tool call contributes evidence. The API deduplicates by file and record ID or document and page, preserving first-seen order. Tool provenance alone cannot prove that the generated answer is supported.

The API returns `session_id`, `answer`, `route`, and `sources`; Streamlit displays the answer and source list. User and assistant messages are saved locally under the session ID in the chat SQLite database.

## 7. Customer intake and officer registration

The customer form is independent of chat. It collects policy number, incident date, vehicle, damage type, reported severity, description, amount claimed and evidence marked available. `submit_claim()` validates those fields, calculates checklist gaps, then inserts a `claim_submissions` row in `data/knowledgehub.sqlite`. A resubmission updates the same row only when it is waiting for more information and belongs to the selected demo customer.

The SQLite row contains submission ID/time, customer ID, policy and incident fields, description, claimed amount, evidence-present/missing JSON, status, officer note and eventual claim ID. Typical states are:

```text
submitted -> needs_information -> submitted -> registered
```

The officer queue sees pending submissions. The UI shows the selected policy’s sample coverage result and evidence checklist. The officer must enter a note; registration is blocked while required evidence is missing. Choosing hold records an officer note and moves the submission to `needs_information`.

Registration assigns the next available `CLM-####` without modifying bundled `claims.json`. `claims_data.get_claim()` and `get_all_claims()` adapt registered SQLite rows to the same claim shape as seed JSON. This lets downstream assessment reuse the same claim-loading function.

**Ownership boundary:** customer-facing claim/policy chat lookups and customer resubmission lists use the selected demo customer ID. Officer queue and reviewer functions operate across records. Rows with no customer ID are not returned by a customer-scoped lookup. These are application-level demo filters only; the user selector is not authentication.

## 8. Assessment and human-review graph

Assessment is a separate LangGraph compiled in `claims/assessment.py`. The API uses the SQLite `SqliteSaver` in `data/knowledgehub.sqlite`; the same execution ID resumes a paused workflow after process restarts.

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
3. `retrieve_evidence` searches policy/SOP passages as a claims officer; if the API key is absent or the Chroma index is empty, it falls back to local synthetic PDFs.
4. `calculate_estimate` applies parts, labour, severity multiplier and tax from the rate card.
5. `prepare_report` uses fixed routing rules to set a preliminary recommendation, includes coverage, evidence gaps, estimate and citations, then creates an idempotent review request. The recommendation is `preliminary_only`, not a decision.
6. `await_human_review` interrupts with a compact review package and accepted decision names. LangGraph checkpoints state under the execution thread.
7. FastAPI verifies the review ID matches that paused thread, validates branch-specific fields, and invokes `Command(resume=...)`.
8. `apply_human_decision` records a decision and audit event. `approve`, `override`, and `request_more_information` map to statuses; none means settlement/payment authorization.

The preliminary assessment endpoint is `POST /claims/{claim_id}/preliminary-assessment`; its decision endpoint is `POST /reviews/{review_id}/decision`. Streamlit keeps the returned execution and review IDs. Only FastAPI resumes the graph. The ledger rejects duplicate decisions, including attempts from another paused session. Review-request/decision audit rows and graph checkpoints persist in separate tables in `knowledgehub.sqlite`.

## 9. Persistence and data ownership

| Store | Data | Lifetime / source of truth |
|---|---|---|
| `data/KnowledgeHub_Synthetic_Data_Pack/structured_data/*.json` | Seed claims, policies, rules, rate card and fixtures | Bundled read-only fictional source data |
| `data/KnowledgeHub_Synthetic_Data_Pack/metadata/document_metadata.json` and PDFs | Document manifest and originals | Bundled source corpus |
| `data/chroma/` | Embedded chunks and Chroma metadata | Local persistent search index; rebuildable from PDFs |
| `data/knowledgehub.sqlite` | Customer submissions, review requests/decisions, chat history, and assessment checkpoints in separate tables | Local persistent application data |

SQLAlchemy creates missing application tables on a fresh installation. Startup ignores the old split databases.

Seed JSON is not edited when a customer claim is registered. The registered row is adapted at read time.

## 10. HTTP boundaries and errors

| Endpoint | Data flow |
|---|---|
| `GET /health` | Reports process/data/index availability without model calls |
| `POST /knowledge/search` | Role-filtered document search; returns evidence snippets |
| `POST /chat` | Validates question/role/customer/session ID, runs Gemini and saves the conversation |
| `POST /claims/{claim_id}/preliminary-assessment` | Invokes assessment graph until failure or reviewer interrupt |
| `POST /reviews/{review_id}/decision` | Validates paused thread and decision, resumes graph, returns status/audit |
| `GET /cases/{claim_id}/audit` | Returns persisted review request and decision history for a claim |

Duplicate execution IDs and competing decisions can return 409. FastAPI maps validation errors to 422, permissions to 403, unavailable services to 503 and unknown claims/reviews to 404 where handled. Streamlit catches request errors and displays a user-facing message. The API has no authentication or server-verified role/customer identity.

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

See the [claims evaluation guide](evaluation.md) for role-specific retrieval checks.
