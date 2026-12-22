# KnowledgeHub architecture and end-to-end data flow

KnowledgeHub uses synthetic claims for training. A basic username/password login issues JWTs for API requests. Keep the API local and use fictional data only.

## 1. System at a glance

### Business logic

```mermaid
flowchart LR
    Customer[Customer selects a linked demo policy and vehicle] --> Submit[Customer submits a request]
    Submit --> Officer[Officer checks evidence]
    Officer --> Ready{Evidence complete?}
    Ready -->|No| Return[Officer requests missing items]
    Return -->|Resubmit| Customer
    Ready -->|Yes| Register[Officer registers the claim]
    Register --> Report[System prepares the report]
    Report --> Review[Reviewer chooses the next step]
    Review --> History[Save decision and reason]
```

### Technical logic

```mermaid
flowchart TD
    UI[Streamlit interface] -->|Authenticated HTTP read/write| API[FastAPI]
    API --> Assessment[LangGraph assessment]
    API --> Chat[LangGraph chat with Gemini]
    API --> Data[Python data services]
    Assessment --> Data
    Chat --> Data
    Data --> DB[(SQLite)]
    Assessment --> Local[Local PDF search and Python rules]
    Local --> JSON
    Tools[Chat tools]
    Chat --> Tools
    Tools --> JSON[Policy and rate JSON]
    Tools --> Chroma[Chroma PDF search]
```

## 2. Runtime components and source map

| Component | Responsibility |
|---|---|
| `frontend/ui/dashboard.py` | Role-scoped claims overview, charts, search and navigation |
| `frontend/app.py` | Sidebar, session setup and page selection |
| `frontend/ui/` | Chat, claims, intake, review, history and shared HTTP client |
| `backend/src/knowledge_hub/chat/chat_prompt.py` | Gemini instructions |
| `backend/src/knowledge_hub/chat/chat_graph.py` | Agent and tool nodes, conditional routing |
| `backend/src/knowledge_hub/chat/chat_tools.py` | Tool descriptions and access scope |
| `backend/src/knowledge_hub/api/api.py` | FastAPI setup and health check |
| `backend/src/knowledge_hub/api/auth.py` | Demo login, signed JWT creation, and role checks |
| `backend/src/knowledge_hub/api/reads.py` | Authenticated dashboard, intake, claim, timeline, chat-history and review-queue reads |
| `backend/src/knowledge_hub/api/assistant.py` | Chat and knowledge search endpoints |
| `backend/src/knowledge_hub/api/cases.py` | Assessment, review and audit endpoints with SQLite checkpoints |
| `backend/src/knowledge_hub/chat/chat_agent.py` | Prepare messages, run Gemini and collect citations |
| `backend/src/knowledge_hub/data/chat_history.py` | Full SQL conversation history |
| `backend/src/knowledge_hub/claims/checkpoints.py` | Shared SQLite LangGraph checkpoint saver |
| `backend/src/knowledge_hub/claims/claims_service.py` | Claim lookup and policy rules |
| `backend/src/knowledge_hub/retrieve/claims_rag.py` | Indexed search and citation formatting |
| `backend/src/knowledge_hub/retrieve/offline_pdf_search.py` | Local PDF search for evaluation and offline assessments |
| `backend/src/knowledge_hub/claims/assessment_graph.py` | Graph construction and conditional routing |
| `backend/src/knowledge_hub/claims/assessment_supervisor.py` | Conditional routing, validation, failure handling and retry selection |
| `backend/src/knowledge_hub/claims/assessment_agents.py` | Independent policy, evidence and estimate specialists |
| `backend/src/knowledge_hub/claims/assessment_nodes.py` | Claim checks, report creation, reviewer interrupt and decision recording |
| `backend/src/knowledge_hub/data/claims_data.py` | Initialize and query SQLite claims and policies, load scenario data |
| `backend/src/knowledge_hub/data/intake_rules.py` | Customer input validation and evidence requirements |
| `backend/src/knowledge_hub/data/claim_intake.py` | SQLite persistence, ownership checks and officer registration |
| `backend/src/knowledge_hub/retrieve/hybrid_search.py` | Hybrid retrieval and offline keyword search |
| `backend/src/knowledge_hub/retrieve/metadata.py` | Role-based document types and access levels for indexed and offline search |
| `backend/src/knowledge_hub/retrieve/rag.py` | Grounded answer generation for the evaluation benchmark |
| `backend/src/knowledge_hub/data/reviews.py` | Review requests and decision history |
| `backend/src/knowledge_hub/ingest/` | PDF loading, recursive chunking, embeddings and Chroma storage |
| `backend/src/knowledge_hub/config/settings.py` | Project paths, model names, Chroma settings and chunk settings from environment |

### External/local services

- **Gemini API:** embeddings during indexing/search, chat tool selection and answer writing, and the policy-text advisory in assessment when configured.
- **Chroma:** local persistent vector collection `knowledgehub_claims` for the synthetic document corpus.
- **SQLite:** claims, policies, local intake, chat sessions and messages, assessment checkpoints, review-request and review-decision records.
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
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `700` / `100` defaults |
| `KNOWLEDGEHUB_API_URL` | Streamlit’s API address; defaults to `http://127.0.0.1:8001` |
| `OFFICER_USERNAME` / `OFFICER_PASSWORD` | Demo officer account; defaults to `officer` / `officer` |
| `REVIEWER_USERNAME` / `REVIEWER_PASSWORD` | Demo reviewer account; defaults to `reviewer` / `reviewer` |
| `CUSTOMER_USERNAME` / `CUSTOMER_PASSWORD` | Demo customer account; defaults to `customer` / `customer` |
| `JWT_SECRET_KEY` | Secret used to sign API access tokens; set a long random value before sharing |
| `JWT_EXPIRE_MINUTES` | Token lifetime; defaults to 480 minutes |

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

The ingestion command in `backend/scripts/ingest_claims_pack.py` loads the PDFs listed in the manifest and builds the `knowledgehub_claims` collection. It uses `RecursiveCharacterTextSplitter` for all pages.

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

This entry point embeds only PDFs. SQLite stores claim and policy records. Python reads coverage rules and rates from JSON. The index contains policy, SOP and historical-claim document types. Index creation requires the embedding provider and configured key.

## 5. Retrieval: question to cited passages

`search_claim_documents()` in `retrieve/claims_rag.py` validates role, query and result count, then applies both source-type and document `access_level` rules:

- Customer and claims officer: `policy`, `sop`.
- Claims reviewer: `policy`, `sop`, `historical_claim`.
- Customer: `access_level=shared`.
- Claims officer: `access_level=shared` or `claims_officer`.
- Claims reviewer: `access_level=shared`, `claims_officer` or `claims_reviewer`.

Both filters are applied inside Chroma before dense and BM25 retrieval, then checked again on returned documents. Missing or disallowed `access_level` metadata fails closed. `source_type` limits content categories; `access_level` enforces the manifest's document ACL.

```mermaid
flowchart LR
    Q["Original query"] --> Filter["Filter by allowed source_type and access_level"]
    Filter --> Dense["Chroma similarity search"]
    Filter --> Keywords["BM25 keyword search"]
    Dense --> Fusion["LangChain reciprocal rank fusion"]
    Keywords --> Fusion
    Fusion --> Limit["Top-k distinct pages"]
    Limit --> Cite["Return text, document_id,\nsource_type, section"]
```

Chroma finds similar passages and BM25 finds matching words within the same permitted documents. LangChain combines both rankings by chunk ID using equal weights. The application keeps one citation per document and section. Offline evaluation uses a separate LangChain keyword retriever.

For a known claim, assessment and coverage chat read the exact PDF linked by the SQLite policy record. Assessment searches procedures locally by keyword. General chat uses indexed hybrid search. Policy comparisons restrict that search to the distinct policy documents linked in SQLite.

## 6. Chat agent, context, and tools

### Request boundary

Streamlit calls `POST /auth/login` with a username and password, then sends the returned JWT as a bearer token on every data request. FastAPI derives the role from the signed token, checks customer scope, and returns the allowed records. Streamlit also validates the signed token on each rerun before displaying a page. UI modules do not call SQLite services directly. Customer chat and intake still include a selected demo `customer_id`.

Gemini selects tools using the question, previous messages and tool descriptions.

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
| `search_policy_documents` | Role-filtered policy/SOP/history search through hybrid search. | Cited passage records |
| `lookup_claims` | SQLite claims; exact ID/damage type or role-visible list. Customer sees only own registered claims. | `{ok, claims}` |
| `lookup_policy` | Exact policy record; customer policy lookup checks selected demo-customer ownership. | Policy record or safe no-match |
| `check_claim_coverage` | Deterministic period/rule checks for an identified claim. | Claim plus coverage result |
| `estimate_repair_cost` | Deterministic `calculate_estimate()` using the rate card; severity defaults to moderate. | Estimate or missing vehicle type |

Coverage checks are deterministic training rules, not final insurance decisions. Estimates are indicative only.

### Agent response and citations

The agent receives the original question, conversation history, selected role, and tool results. It is instructed not to invent facts or citations. General coverage explanations are grounded in retrieved policy wording and distinguished from claim-specific decisions. Each tool call contributes evidence. The API deduplicates by file and record ID or document and page, preserving first-seen order. Tool provenance alone cannot prove that the generated answer is supported.

The API returns `session_id`, `answer`, `route`, and `sources`; Streamlit displays the answer and source list. User and assistant messages are saved locally under the session ID in the chat SQLite database.

## 7. Customer intake and officer registration

Officers see submitted requests in **Pending requests**. A request keeps its SUB- number through corrections. Registration adds a CLM- number to the same SQLite row. **Claim records** shows both numbers for registered requests. Preloaded JSON claims have only a CLM- number.

The selected customer demo profile owns the request from submission through registration and review. For claim intake, each profile has a small explicit mapping to its demo policies and vehicle types in `DEMO_CUSTOMER_ASSETS` in `data/claim_intake.py`. The customer options endpoint returns only those mapped policies; the form derives the vehicle type from the selected policy. `submit_claim()` checks the mapping again, so a direct API request cannot use another demo profile's policy or submit a mismatched vehicle type. These are fictional fixtures, not verified policy ownership or vehicle registration records. The dashboard distinguishes sample claims from customer submissions.

`data/claim_timeline.py` combines submission dates, `claim_events`, review requests and decisions. After registration, the owner can reply once to the latest reviewer information request. This changes the displayed status to **Information received**. The officer confirms a new assessment using the previous review ID. The customer reply remains visible in the timeline for human review. It never changes verified evidence automatically.

The customer form is independent of chat. It first requests `GET /intake/options?customer_id=...`, which returns only the policies mapped to that selected demo profile and each policy's vehicle type. The customer chooses a linked policy; the form derives rather than separately asks for the vehicle type. It then collects incident date, damage type, reported severity, description, amount claimed and evidence marked available. Streamlit posts the form to `POST /submissions`; FastAPI calls `submit_claim()`, which validates the customer/policy/vehicle mapping and other fields, calculates checklist gaps, then inserts a `claim_submissions` row in `data/knowledgehub.sqlite`. A resubmission updates the same row only when it is waiting for more information and belongs to the selected demo customer.

The SQLite row contains submission ID/time, customer ID, policy and incident fields, description, claimed amount, evidence-present/missing JSON, status, officer note and eventual claim ID. Typical states are:

```text
submitted -> needs_information -> submitted -> registered
```

The officer queue sees pending submissions. The UI shows the selected policy’s sample coverage result and evidence checklist. The officer must enter a note; registration is blocked while required evidence is missing. Streamlit posts registration to `/submissions/{id}/register` or hold to `/submissions/{id}/hold`; FastAPI verifies the officer role before calling the write service.

**Register and send for assessment** saves the claim, then calls the preliminary assessment API. If that call fails, the officer can retry from **Claim records** without registering again. **Review** and the reviewer dashboard show only claims with an undecided review request. History and structured claim lookups in reviewer chat include only claims sent for review. Opening one retrieves the paused report. If a legacy checkpoint is missing, the API rebuilds the workflow with the saved recommendation and citations and recalculates coverage and cost.

Registration assigns the next available `CLM-####` and writes the claim and submission update in one transaction. The `claims` table holds the registered details. The `claim_submissions` table keeps the original request and officer note; the officer Claim record API reads that note from the linked submission. Each new review request also stores the full preliminary report and each decision stores its reviewer/reason, so Claim records and History can display them after the decision. For older requests, the API tries the saved LangGraph checkpoint; if that is missing, the UI indicates the full report was not saved. Customer replies are sent to `POST /claims/{claim_id}/customer-response`; the API checks the customer role before writing the timeline event.

**Ownership boundary:** customer-facing claim/policy chat lookups, intake policy choices and customer resubmission lists use the selected demo customer ID. The officer handles intake. The reviewer opens an existing assessment using its pending review ID. Rows with no customer ID are not returned by a customer-scoped lookup. Customer profile selection is still a demo selector, not verified identity; the static policy/vehicle mapping is only a training fixture.

## 8. Assessment and human-review graph

Gemini is used in chat and for an advisory policy-text comparison in assessment when `GOOGLE_API_KEY` is configured. The policy specialist checks deterministic coverage rules. Once the specialist checks finish, report preparation compares the claim description with the linked policy wording using Gemini. Its structured result is marked as consistent, conflicting, or unclear and includes supporting/missing details and the page references. Gemini cannot change the Python coverage result or make the final decision. The evidence specialist supplies citations, the estimate specialist uses the rate card, and Python builds the preliminary report. Without a key or when the model call fails, the deterministic result is kept and the report marks the AI text comparison unavailable. The graph is compiled in `claims/assessment_graph.py`; the API saves checkpoints in SQLite so a paused workflow can resume after a restart.

### Assessment state

| Field | Produced by |
|---|---|
| `claim_id`, `execution_id` | Assessment request |
| `claim` | `load_claim` from structured claim service |
| `policy_result` | `policy_agent` from deterministic coverage rules |
| `evidence` | `evidence_agent` from local PDFs or saved citations |
| `estimate` | `estimate_agent` from rate-card JSON |
| `issues` | `validate_results` after each parallel round |
| `report`, `review_request` | `prepare_report` marks the report incomplete if issues remain |
| `reviewer_input` | Value supplied to LangGraph `interrupt()` on resume |
| `reviewer_decision`, `audit` | `apply_human_decision` and SQLite review ledger |
| `status`, `events` | The report records parallel checks in a fixed display order |

### Failure handling

Each specialist checks its own inputs. Missing fields skip only the affected specialist. The graph records zero attempts for a skipped check. For example, missing severity leaves the estimate unavailable while policy and evidence checks can still succeed.

The graph allows two retries after the first attempt for timeouts, connection errors and transient service failures. Each specialist attempt has five seconds. The optional wording check runs separately with a 15-second Gemini deadline, one retry for temporary server errors and an overall 17-second wait limit. A reviewer opening a pending report can request a fresh comparison if the original was unavailable. The fresh result is displayed for that session without rewriting the checkpoint or audit record. Each branch stores its attempt count in state. The graph has a separate limit of 16 steps per invocation. The human pause has no deadline.

Only read-only checks run in background threads. A timeout stops waiting and discards late results. The thread can continue until its work returns. A process-wide cap of 12 simultaneous checks bounds resource use. Report creation and decision writes stay outside the retry loop.

### Node-by-node flow

```mermaid
flowchart TD
    S((START)) --> Load["load_claim\nSQLite claims table"]
    Load --> Found{"claim found?"}
    Found -->|no| Stop((END: failed))
    Found -->|yes| Dispatch[Select checks]
    Dispatch --> Policy[Policy agent]
    Dispatch --> Evidence[Evidence agent]
    Dispatch --> Estimate[Estimate agent]
    Policy --> Check{Validate results}
    Evidence --> Check
    Estimate --> Check
    Check -->|Retry transient failures only| Dispatch
    Check -->|All checks passed| Report[Prepare report]
    Check -->|Inputs missing or check unavailable| Report
    Report --> Pause[Human review]
    Pause -->|resume with reviewer input| Decision["apply_human_decision\nvalidate + append audit decision"]
    Decision --> Finish((END))
```

1. `load_claim` looks up one claim; unknown IDs take a controlled failed path.
2. `policy_agent` checks policy dates, type and exclusions.
3. `evidence_agent` searches policy/SOP pages locally and returns citation IDs/page numbers. On a resumed review it reuses saved citations.
4. `estimate_agent` applies parts, labour, severity multiplier and tax from the rate card.
5. `prepare_report` uses fixed routing rules to suggest a specific action and adds the coverage reason, optional Gemini wording check, evidence gaps, estimate and citations. The full report is saved with the review request. The recommendation is preliminary, not a decision.
6. `await_human_review` interrupts with a compact review package and accepted decision names. LangGraph checkpoints state under the execution thread.
7. FastAPI verifies the review ID matches that paused thread, validates branch-specific fields, and invokes `Command(resume=...)`.
8. `apply_human_decision` records a decision and audit event. `approve`, `override`, and `request_more_information` map to statuses; none means settlement/payment authorization.

During report preparation, `apply_review_guidance()` combines the checklist and coverage rules with a completed wording comparison. The prompt omits the Python coverage result. A conflict changes ordinary human review to `review_policy_conflict`. An unclear match changes it to `verify_policy_wording`. Both stay in the same reviewer queue. If information is missing, checks failed or coverage rules indicate an exclusion, the original action takes priority and the wording concern appears alongside it. A consistent or unavailable comparison leaves the recommendation unchanged.

The cited pages identify the text supplied to Gemini. Retrieval can miss relevant wording, and the model can misinterpret a page. Reviewers verify the policy before deciding. The tests check how the workflow handles each match value. They do not measure the accuracy of the comparison.

The preliminary assessment endpoint is `POST /claims/{claim_id}/preliminary-assessment`; its decision endpoint is `POST /reviews/{review_id}/decision`. Streamlit keeps the returned execution and review IDs. Only FastAPI resumes the graph. The ledger rejects duplicate decisions, including attempts from another paused session. Review-request/decision audit rows and graph checkpoints persist in separate tables in `knowledgehub.sqlite`.

## 9. Persistence and data ownership

| Store | Data | Lifetime / source of truth |
|---|---|---|
| `data/KnowledgeHub_Synthetic_Data_Pack/structured_data/*.json` | Seed claims, policies, rules, rate card and fixtures | Bundled read-only fictional source data |
| `data/KnowledgeHub_Synthetic_Data_Pack/metadata/document_metadata.json` and PDFs | Document manifest and originals | Bundled source corpus |
| `data/chroma/` | Embedded chunks and Chroma metadata | Local persistent search index; rebuildable from PDFs |
| `data/knowledgehub.sqlite` | Claims, customer submissions, review requests/decisions, chat history, and assessment checkpoints in separate tables | Local persistent application data |

FastAPI startup creates missing application tables and seeds the reference claims and policies. Importing Streamlit modules no longer creates tables or seeds rows.

When the claims table is empty, `initialize_data()` imports the ten examples from `claims.json` and any previously registered submissions. After that, `get_claim()` and `get_all_claims()` read SQLite. Sample claims have no customer ID or submission ID.

## 10. HTTP boundaries and errors

| Endpoint | Data flow |
|---|---|
| `POST /auth/login` | Check the configured account and issue a time-limited JWT |
| `GET /auth/me` | Read the signed-in username and role |
| `GET /auth/customer-profiles` | Return the allowed fictional customer profile choices |
| `GET /health` | Reports process/data/index availability without model calls |
| `GET /dashboard` | Return the role/customer-scoped overview records |
| `GET /intake/options?customer_id=...` | For a customer, return only that demo profile's mapped policies and vehicle types plus rate-card/evidence choices; officers receive the complete policy list |
| `GET /submissions` | Return the customer's requests or the officer's pending queue |
| `GET /policies/{policy_number}/check` | Return policy details and the preliminary coverage check for officers |
| `GET /claims/records` | Return records for the officer's Claim records page |
| `GET /claims/{claim_id}/record` | Return one claim with its intake note, coverage, estimate and assessment/review history |
| `GET /reviews/pending` | Return the reviewer-only decision queue |
| `GET /timeline` | Return an owned customer timeline, an officer-visible timeline, or a reviewer timeline for a claim sent for review |
| `GET /chat/sessions` | List chat sessions owned by the signed-in role/profile |
| `GET /chat/sessions/{session_id}/messages` | Read messages only when the session owner matches |
| `GET /cases/reviewed-claims` | List claims sent to review for reviewer history |
| `POST /submissions` | Customer creates or resubmits an intake request |
| `POST /submissions/{submission_id}/register` | Officer registers an eligible request |
| `POST /submissions/{submission_id}/hold` | Officer returns a request for more information |
| `POST /claims/{claim_id}/customer-response` | Customer replies to an open information request |
| `POST /knowledge/search` | Role-filtered document search; returns evidence snippets |
| `POST /chat` | Validates question/role/customer/session ID, runs Gemini and saves the conversation |
| `POST /claims/{claim_id}/preliminary-assessment` | Officers start assessments. Reviewers can reopen a queued assessment with its pending review ID. |
| `POST /reviews/{review_id}/decision` | Verify the review thread, take the reviewer name from the JWT and record the decision |
| `GET /cases/{claim_id}/audit` | Returns persisted review request and decision history for a claim |

Duplicate execution IDs and competing decisions can return 409. FastAPI maps validation errors to 422, permissions to 403, missing/expired JWTs to 401, unavailable services to 503 and unknown claims/reviews to 404 where handled. Streamlit catches request errors and displays a user-facing message.

## 11. Security and operational limits

- The role comes from the JWT login. The customer ID remains a selectable demo value, so customer ownership is not production-grade identity verification.
- Streamlit does not import SQLite data services. Read routes enforce role checks, while the customer profile is still a selectable demo value rather than a verified real identity.
- The review history endpoint and reviewer surfaces are demo-wide; case-level authorization is not implemented.
- The API should bind to localhost for this training workflow. Do not expose it publicly.
- Only synthetic data belongs in this repository/runtime. Do not enter real names, contact details or claims.
- Gemini outputs can be wrong. Deterministic policy/rate-card tools constrain calculations but do not determine real coverage or settlement.
- SQLite files and Chroma are local stores, not a multi-user production persistence architecture. Backups, retention and concurrency controls need production design.
- SQLite is suitable for this local demo; production multi-replica deployments need shared, production-grade stores.

## 12. Verification and source-linked tests

Run the offline suite:

```bash
python -m pip install -e '.[dev]'
python -m pytest -q
```

Relevant coverage is in `tests/test_chat_graph.py`, `tests/test_claim_intake.py`, `tests/test_assessment_api.py`, `tests/test_claims_service.py`, `tests/test_reliability.py` and `tests/test_streamlit_app.py`. A passing suite checks the local behavior; it does not validate Gemini quality or provide production security guarantees.

See the [claims evaluation guide](evaluation.md) for role-specific retrieval checks.
