# KnowledgeHub: story, data, roles, and access

This is a visual guide to what the application represents, what information it uses, how its user personas behave, and where those behaviors live in code. It distinguishes **implemented demo behavior** from **secure RBAC**: this repository does not authenticate users, so the role selector is not a security boundary.

> All people, policies, claims, insurer names, procedures, rates, and claim outcomes in the included pack are fictional. Never use this sample system to decide a real claim.

## At a glance

KnowledgeHub is a synthetic motor-claims assistant for a fictional insurer. A claims worker asks about policy wording, claim procedures, coverage, or a repair estimate. The application retrieves document evidence and/or reads structured records, prepares a preliminary view, and pauses for a human review decision. It records that decision for audit.

```mermaid
flowchart LR
    U[Claims user] --> UI[Streamlit: Chat / Claims / Review / History]
    UI --> API[FastAPI]
    API --> ROUTE[LangGraph chat router]
    ROUTE -->|policy or SOP question| PDF[PDF evidence in Chroma]
    ROUTE -->|claim or coverage question| JSON[Claims + policies + rules JSON]
    ROUTE -->|repair cost question| RATE[Rate card JSON]
    PDF --> ANSWER[Grounded answer with citations]
    JSON --> ANSWER
    RATE --> ANSWER
    UI --> ASSESS[Assessment workflow]
    ASSESS --> REPORT[Preliminary report]
    REPORT --> PAUSE[Human review pause]
    PAUSE --> DECISION[Approve / override / request information]
    DECISION --> DB[(SQLite audit ledger)]
```

## The fictional story

The pack models motor-vehicle claims at **Northstar Assurance**:

1. A claimant reports an incident and a vehicle/part that is damaged or missing.
2. A claims officer checks the claim record, policy dates/type, evidence, and operating procedures.
3. The software can produce an indicative estimate and a preliminary report. It does not authorize repairs, settle a claim, or make the final coverage decision.
4. A reviewer decides whether to approve progression, override the preliminary recommendation, or request missing information.
5. The original recommendation and the human decision remain separate in a review ledger.

For example, synthetic claim `CLM-1004` reports moderate front-bumper damage to a hatchback. It links to `POLICY-5004`, a comprehensive policy. The rule engine returns `needs_review` for potentially covered accidental damage; the report then pauses for human review. The rate card’s training calculation for a moderate hatchback front bumper is INR 29,500 (INR 20,500 parts + INR 4,500 labour + INR 4,500 tax). This is an indicative sample rate, not a quote or a settlement. The claim row’s `estimated_damage_amount` is a separate fixture field and need not equal this calculated estimate.

## What data is included?

The source of truth is `data/KnowledgeHub_Synthetic_Data_Pack/`. Its pack README and `metadata/` folder define the corpus and its metadata.

| Data group | Amount | What it contains | Used by |
|---|---:|---|---|
| Policy PDFs | 6 | Comprehensive, third-party-only, own-damage, theft/fire, deductibles, and policy-period wording (`POL-001`–`POL-006`) | Document retrieval and citations |
| Procedure PDFs (SOPs) | 5 | Registration, accident evidence, inspection, repair estimates, escalation (`SOP-001`–`SOP-005`) | Document retrieval and citations |
| Historical claim PDFs | 8 | Fictional prior-case summaries (`HIST-001`–`HIST-008`) | Reviewer-oriented retrieval examples |
| Structured claims | 10 | `CLM-1001`–`CLM-1010`; policy link, date, vehicle, damage, severity, status, evidence, and a fixture estimate | Deterministic claim tools and UI |
| Structured policy records | 10 | `POLICY-5001`–`POLICY-5010`; linked policy document, dates, type, cancellation, deductible, and insured value | Deterministic policy checks |
| Coverage rules | 7 | Date/expiry, cancellation, third-party own-damage, comprehensive damage, wear/breakdown, theft, and fire examples | Deterministic rule service |
| Repair rate card | 1 | INR part amounts, labour hours by vehicle class, severity multipliers, and tax | Deterministic estimate calculation |
| Workflow scenarios | 8 | Expected routes and required tools for representative claims | Tests and agent demonstrations |
| Evaluation fixtures | 2 files | Retrieval questions and tool test cases | Evaluation/checks, not claim authority |

The PDFs are the primary searchable corpus. Each has a `.txt` mirror for inspection/debugging; **only PDFs should be ingested**. Structured JSON is read directly, not embedded in Chroma. Historical summaries are context only; they cannot override policy wording.

### The ten sample claims

| Claim | Scenario | Status | Notable facts |
|---|---|---|---|
| `CLM-1001` | Windscreen, minor | registered | Front photo and policy schedule present |
| `CLM-1002` | Front bumper, moderate | under_review | Third-party-only policy; own-vehicle damage |
| `CLM-1003` | Rear door, moderate | pending_documents | Close-up damage photos missing |
| `CLM-1004` | Front bumper, moderate | under_review | Comprehensive policy; conditional police report |
| `CLM-1005` | Side mirror, minor | pending_review | Fixture policy period is expired before incident |
| `CLM-1006` | Rear bumper, moderate | registered | Third-party-only policy |
| `CLM-1007` | Front fender, major | escalated | Cancellation effective before incident |
| `CLM-1008` | Theft, major | registered | Police report and keys information missing |
| `CLM-1009` | Engine failure, major | closed | No collision; mechanical-breakdown exclusion example |
| `CLM-1010` | Fire damage, major | registered | Fire-authority report and inspection findings missing |

The source files are `structured_data/claims.json`, `policies.json`, `coverage_rules.json`, `rate_card.json`, and `agent_scenarios/claim_workflow_scenarios.json`.

## Users, personas, and agents are different things

There are **five personas selectable in the Streamlit sidebar**. The FastAPI chat schema accepts **four role strings**. These are not five authenticated accounts: a user can select a persona, and direct API callers can send a role string themselves.

| Sidebar persona (user ID) | Group list produced by UI | Role sent to chat API | What the implementation actually does |
|---|---|---|---|
| `claims_officer` | `shared`, `claims_officer` | `claims_officer` | Chat document search includes policy and SOP source types; not historical-claim source type |
| `hr_manager` | `shared` | `claims_officer` | Despite the displayed `shared` group, chat still sends officer role; chat search is filtered by source type, not `shared` |
| `customer` | `shared` | `claims_officer` | Same mismatch as HR: the group list is not sent to the API as an access decision |
| `reviewer` | `shared`, `claims_officer`, `claims_reviewer` | `claims_reviewer` | Chat search includes policy, SOP, and historical-claim source types |
| `auditor` | `shared`, `claims_officer`, `claims_reviewer` | `claims_reviewer` | Same document-search scope as reviewer; there is no separate read-only auditor permission |

The API also accepts `reviewer` and `auditor` as aliases for the reviewer-capable search path. In `claims_service.py`, all four accepted backend role strings are allowed to use the assistant; only the document source-type list differs. Claim lookup, deterministic coverage lookup, and repair estimation tools are not individually restricted by role.

There are also **four workflow actors** in the separate deterministic agent-team example: a Supervisor routes work to Researcher, Analyst, and Writer (`src/knowledge_hub/agent_team.py`). They are software nodes, not application users and not RBAC roles. Likewise, chat transcript values `user` and `assistant` describe message speakers, not authorization roles.

### What can each screen do?

The Streamlit pages are Chat, Claims, Review, and History. The code does not hide or disable Claims, Review, or History based on the selected persona:

| Screen | Behavior | Enforced user-role check? |
|---|---|---|
| Chat | Sends the question and a role string to `POST /chat`; saves transcript locally | Partial demo gate for role strings and document source types |
| Claims | Reads all synthetic claim JSON, runs coverage and estimate locally | No |
| Review | Prepares a report and lets the operator submit a reviewer ID/decision | No identity or reviewer-role check |
| History | Lists sessions by the selected user label and displays claim audit history by claim ID | No authenticated ownership check; filtering uses the self-selected label |

## How “RBAC” is wired today

### Current request path

```mermaid
sequenceDiagram
    actor Person
    participant UI as Streamlit
    participant Map as allowed_groups_for_user
    participant API as FastAPI /chat
    participant Graph as LangGraph
    participant Search as claims_service.search_claim_documents
    Person->>UI: Select a persona (not login)
    UI->>Map: user_id string
    Map-->>UI: allowed_groups list for display
    UI->>API: question + derived role string
    API->>Graph: answer_chat(question, role)
    Graph->>Graph: check role allow-list; bind five typed tools
    Graph->>Search: model-selected query + role
    Search->>Search: map role to allowed source_type values
    Search-->>Graph: retrieved snippets
    Graph-->>API: answer + source references
    API-->>UI: response
```

### Code map

| Concern | Implementation |
|---|---|
| Persona choices and displayed group list | `scripts/streamlit_app.py` → `main()`, `allowed_groups_for_user()` |
| Persona-to-chat-role conversion | `scripts/streamlit_app.py` → `run_rag_agent()` |
| Request role validation | `src/knowledge_hub/api.py` → `ChatRequest.role` |
| Chat role allow-list and per-task tool binding | `src/knowledge_hub/chat_graph.py` → `_role_allowed()`, `_build_tools()`, `_agent()`, `_execute_tools()` |
| Document source-type restriction | `src/knowledge_hub/claims_service.py` → `search_claim_documents()` |
| Intended metadata access-filter helper, used in a separate metadata demo path | `src/knowledge_hub/metadata.py` → `build_access_filter()`, `metadata_search()` |
| Metadata attached during indexing | `scripts/ingest_claims_pack.py` → `load_claims_pdfs()` |
| Review decision validation and persistence | `api.py` → `ReviewDecisionRequest`, `/reviews/{review_id}/decision`; `reliability.py` → `record_review_decision()` |

The general-purpose `metadata_search()` helper can combine requested metadata filters with a fail-closed `source_group` filter when the caller supplies `allowed_groups`. It is **not** the retrieval function used by the current claims chat API. The claims index stores `access_level` and `source_group`, but `search_claim_documents()` currently filters on `source_type` only.

### Important security limitations

This is a local training app, not production access control:

1. **No authentication:** `user_id`, `reviewer_id`, and `role` are client-supplied labels. No identity provider, login, signed token, or server-side user/role mapping is present.
2. **Fail-open UI mapping:** `allowed_groups_for_user()` returns all three groups for an unrecognized value. Do not use that fallback as a permission policy.
3. **Group/role mismatch:** the UI computes groups, but `run_rag_agent()` sends only `claims_officer` or `claims_reviewer`. The backend does not receive or enforce the displayed group list.
4. **Metadata access labels are not the current claims-chat gate:** `access_level`/`source_group` are attached to chunks, but the claims search path currently enforces a role-to-`source_type` allow-list instead.
5. **Other capabilities are not role-gated:** claims JSON, coverage, estimates, review submission, and audit endpoints do not check the caller’s authenticated identity or persona.
6. **Review identity is an assertion:** the API validates that `reviewer_id` is non-empty and records it, but does not prove who supplied it.
7. **History ownership is not secured:** the chat database is local SQLite; its user label is used as a query filter, not authenticated ownership. The claim audit endpoint is not user-scoped.
8. **Network boundary:** the API has no authentication and should remain local. Do not expose it publicly or put real/sensitive data in it.

So the precise description is **demo role-based document filtering**, not secure end-to-end RBAC.

### Target production authorization flow

```mermaid
flowchart LR
    LOGIN[Verified login / identity provider] --> TOKEN[Validated server-side identity]
    TOKEN --> MAP[Server-owned user → role mapping]
    MAP --> POLICY[Authorization policy: action + resource + claim scope]
    POLICY -->|allow| FILTER[Build mandatory access filter before retrieval]
    POLICY -->|deny| DENY[403 + security audit event]
    FILTER --> TOOL[Authorized tool / endpoint]
    TOOL --> AUDIT[Audit actor from verified identity]
```

For real RBAC, every protected endpoint must authorize on the server; derive roles from verified credentials, not a Streamlit selectbox or request body. Apply document and claim-scope filters before ranking or returning data. Enforce reviewer-only decisions and audit ownership. Add tests for each role/action/resource combination and for denial paths. Keep this out of the current local demo unless explicitly implementing production security.

## What the chat tools do

There is no keyword-based triage or ReAct loop. A planner agent reads the complete question once and returns a typed plan. LangGraph then visits the specialist agents in a fixed order; each runs only when selected and performs deterministic data access/calculation. A writer agent produces the final response from those results.

| Tool | Data source | What it does |
|---|---|---|
| `claim_lookup` | `claims.json` | Finds claim records by exact ID or extracted damage type |
| `rate_card_estimate` | `claims.json`, `rate_card.json` | Loads estimate inputs from a claim ID or uses extracted damage, vehicle, and severity fields |
| `policy_lookup` | `policies.json` | Looks up policy dates, type, status, deductible, and insured value |
| `coverage_check` | `claims.json`, `policies.json`, `coverage_rules.json` | Applies deterministic date, cancellation, policy-type, and coverage-rule checks for a claim |
| `document_retrieval` | Indexed policy, SOP, and role-permitted historical PDFs in Chroma | Finds cited source passages for wording/procedure questions |

For example, the planner extracts `damage_type="fire_damage"` from “What is the policy number for fire damage?” The claim specialist reads `claims.json`; the matching claim row contains `POLICY-5010`. For a coverage question, the planner selects claim lookup, coverage, and document retrieval; the graph runs those specialists in the same fixed order every time.

```mermaid
flowchart TD
    Q[Complete question] --> PLAN[Planner agent extracts one typed plan]
    PLAN --> C[Claim agent]
    C --> E[Rate-card agent]
    E --> P[Policy agent]
    P --> COVER[Coverage agent]
    COVER --> K[Document-retrieval agent]
    K --> WRITE[Writer agent]
    C --> DATA[JSON / PDF tools]
    E --> DATA
    P --> DATA
    COVER --> DATA
    K --> DATA
    DATA --> STATE[Shared LangGraph state]
    STATE --> WRITE
    WRITE --> A[Grounded answer and citations]
```

The planner uses an LLM for language understanding and field extraction, so its plan/text are not mathematically deterministic. After the plan is created, the graph follows fixed edges: no specialist can call another agent or repeat a tool in a loop. The application owns data lookup, coverage rules, rate calculation, and role-filtered retrieval. Estimates remain training-only, not personalized quotes.

## Preliminary assessment and review lifecycle

```mermaid
stateDiagram-v2
    [*] --> ClaimLoaded
    ClaimLoaded --> PolicyChecked: JSON date/type rules
    PolicyChecked --> EvidenceRetrieved: policy + SOP PDFs
    EvidenceRetrieved --> EstimateCalculated: rate-card JSON
    EstimateCalculated --> PreliminaryReport
    PreliminaryReport --> AwaitingHumanReview
    AwaitingHumanReview --> ApprovedForProgression: approve
    AwaitingHumanReview --> OverriddenForProgression: override + replacement
    AwaitingHumanReview --> MoreInformationRequested: missing items
    ApprovedForProgression --> AuditLedger
    OverriddenForProgression --> AuditLedger
    MoreInformationRequested --> AuditLedger
```

The implementation is in `src/knowledge_hub/assessment.py`. It loads a claim, checks rules, retrieves evidence, calculates an estimate, and pauses with a LangGraph interrupt. The reviewer choice is validated and recorded by `reliability.py` in `data/knowledgehub_reviews.sqlite`. The original recommendation is retained separately from the later reviewer decision. FastAPI’s checkpoint is in process memory, so an API restart loses pending graph checkpoints even though completed review rows persist in SQLite.

### Where a bumper estimate comes from

```text
Question → LLM extracts claim_id or estimate fields
         → rate_card_estimate tool
         → rate_card.json: parts + labour hours × vehicle-class rate
         → severity multiplier → tax → indicative INR total
```

The shared calculator is `assessment.calculate_estimate(damage_type, vehicle_type, severity)`. For a moderate hatchback front bumper: part items total INR 20,500; 5 labour hours × INR 900/hour = INR 4,500; tax at 18% = INR 4,500; total = **INR 29,500**. This calculation does not apply policy coverage, deductibles, depreciation, contractor pricing, or repair authorization.

## Start points for exploring the code

1. Start with `scripts/streamlit_app.py` → `main()` and choose Chat, Claims, Review, or History.
2. Follow chat through `run_rag_agent()` → `api.chat()` → `chat_graph.answer_chat()`.
3. Follow role-based document filtering through `claims_service.search_claim_documents()`.
4. Inspect source inventory in `metadata/document_metadata.json`; read PDF ingestion in `scripts/ingest_claims_pack.py`.
5. Follow structured claim lookup and rule checks in `claims_data.py` and `claims_service.py`.
6. Follow review pause/resume in `assessment.py`, `api.py`, and `reliability.py`.

Related references: [data-pack handling](../data/README.md), [architecture](ARCHITECTURE.md), [topic guide index](guides/README.md), and [local operating notes](release_guide.md).
