# KnowledgeHub: story, data, roles, and access

This is a visual guide to what the application represents, what information it uses, how its user personas behave, and where those behaviors live in code. It distinguishes **implemented demo behavior** from **secure RBAC**: this repository does not authenticate users, so the role selector is not a security boundary.

> All people, policies, claims, insurer names, procedures, rates, and claim outcomes in the included pack are fictional. Never use this sample system to decide a real claim.

## At a glance

KnowledgeHub is a synthetic motor-claims assistant for a fictional insurer. A claims worker asks about policy wording, claim procedures, coverage, or a repair estimate. The application retrieves document evidence and/or reads structured records, prepares a preliminary view, and pauses for a human review decision. It records that decision for audit.

```mermaid
flowchart LR
    U[Customer / Claims Officer / Claims Reviewer] --> UI[Role-based demo pages]
    UI --> API[FastAPI]
    API --> SUP[LangGraph supervisor: extract + validate intent]
    SUP --> WORKERS[Selected LangChain worker agents]
    WORKERS -->|claim / policy / coverage / estimate| JSON[Structured JSON]
    WORKERS -->|wording / procedure| PDF[PDF evidence in Chroma]
    JSON --> STATE[Shared graph tool results]
    PDF --> STATE
    STATE --> ANSWER[Writer: answer with citations]
    ANSWER --> API
    UI --> ASSESS[Assessment workflow]
    ASSESS --> REPORT[Preliminary report]
    REPORT --> PAUSE[Human review pause]
    PAUSE --> DECISION[Approve / override / request information]
    DECISION --> DB[(SQLite audit ledger)]
```

## The fictional story

The pack models motor-vehicle claims at **Northstar Assurance**:

1. A customer submits a claim request with policy, incident, vehicle, damage, amount, and available-evidence details.
2. A claims officer reviews the request, sample policy check, and evidence checklist. The officer can hold it for more information or register it for assessment.
3. A registered claim enters the existing assessment workflow, which produces an indicative estimate and preliminary report. It does not authorize repairs, settle a claim, or make the final coverage decision.
4. A claims reviewer decides whether to approve progression, override the preliminary recommendation, or request missing information.
5. The original recommendation and human decision remain separate in a review ledger.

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
| Runtime claim intake | SQLite | Customer ID, submissions, officer notes/status, and registered claims | Customer File a claim form, officer Claim intake queue |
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

There are **three demo personas**: Customer, Claims Officer, and Claims Reviewer. These are selectable labels, not authenticated accounts; direct API callers can still submit a role string themselves.

| Persona | Main screens | Document access in chat |
|---|---|---|---|
| `customer` | Chat, File a claim | Shared policy/SOP documents and only the selected demo user's registered claims/policies; no historical-claim PDFs |
| `claims_officer` | Chat, Claims, Claim intake | Shared and officer documents; can inspect claims, review submissions, and register them for assessment |
| `claims_reviewer` | Chat, Review, History | Shared, officer, reviewer, and historical-claim documents; can inspect a preliminary report and record a review decision |

Chat accepts only these three role strings. Document retrieval is scoped by role, with historical claim PDFs reserved for claims reviewers. The role selector is a teaching/demo convenience and not a security boundary.

Important: the persona distinction is not enforced across every capability. In particular, the structured JSON tools are not individually restricted by role; this remains a local synthetic-data demo, not production authorization.

Workflow nodes are software components, not application users or RBAC roles. Likewise, chat transcript values `user` and `assistant` describe message speakers, not authorization roles. The former standalone deterministic agent-team example was removed during refactoring.

### What can each screen do?

The Streamlit navigation is persona-specific:

| Persona | Available screens | Purpose |
|---|---|---|
| Customer | Chat, File a claim | Ask general policy/procedure questions or submit/update a synthetic claim request |
| Claims Officer | Chat, Claims, Claim intake | View seeded/registered claim facts, coverage, estimates; manually screen and register customer submissions |
| Claims Reviewer | Chat, Review, History | Review the processed preliminary report, make a recorded decision, inspect history |

**Claims Officer vs Claims Reviewer:** the officer screens intake, checks policy dates/rules and evidence, and decides whether the submission is ready for assessment. Registration creates a claim record. The reviewer then checks the preliminary report for completeness and compliance and records whether to approve progression, override the recommendation, or request more information. No role makes a real settlement decision.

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
    UI->>Map: selected persona
    Map-->>UI: document groups and visible pages
    UI->>API: question + persona role
    API->>Graph: answer_chat(question, role)
    Graph->>Graph: supervisor extracts and validates a typed plan
    Graph->>Graph: dispatch selected worker agents in fixed priority
    Graph->>Search: model-selected query + role
    Search->>Search: map role to allowed source_type values
    Search-->>Graph: retrieved snippets
    Graph-->>API: answer + source references
    API-->>UI: response
```

### Code map

| Concern | Implementation |
|---|---|
| Persona choices, visible pages, and document groups | `scripts/streamlit_app.py` → `main()`, `allowed_groups_for_user()` |
| Persona sent to chat API | `scripts/streamlit_app.py` → `run_rag_agent()` |
| Customer intake and officer registration | `scripts/streamlit_app.py` → `render_file_claim_page()`, `render_intake_page()`; `src/knowledge_hub/data/claim_intake.py` |
| Runtime intake and registered claims | `data/knowledgehub_intake.sqlite` via `knowledge_hub.data.claim_intake`; seeded JSON remains unchanged |
| Request role validation | `src/knowledge_hub/api/api.py` → `ChatRequest.role` |
| Intent extraction, plan validation, supervisor routing, and worker agents | `src/knowledge_hub/api/chat_graph.py` → `_extract_request()`, `_validate_plan()`, `_supervisor()`, `_run_worker()` |
| Document source-type restriction | `src/knowledge_hub/claims/claims_service.py` → `search_claim_documents()` |
| Metadata filters | `src/knowledge_hub/retrieve/metadata.py` |
| Metadata attached during indexing | `scripts/ingest_claims_pack.py` → `load_claims_pdfs()` |
| Review decision validation and persistence | `src/knowledge_hub/api/api.py` → `ReviewDecisionRequest`, `/reviews/{review_id}/decision`; `src/knowledge_hub/retrieve/reliability.py` → `record_review_decision()` |

The general-purpose `metadata_search()` helper can combine requested metadata filters with a fail-closed `source_group` filter when the caller supplies `allowed_groups`. It is **not** the retrieval function used by the current claims chat API. The claims index stores `access_level` and `source_group`, but `search_claim_documents()` currently filters on `source_type` only.

### Important security limitations

This is a local training app, not production access control:

1. **No authentication:** `user_id`, `reviewer_id`, and `role` are client-supplied labels. No identity provider, login, signed token, or server-side user/role mapping is present.
2. **UI navigation is not authorization:** hiding Claims/Review/History links is a simple demo experience, not a server-enforced permission check.
3. **Role is caller-supplied:** the API accepts the three documented persona strings but cannot verify who is using them.
4. **Metadata access labels are not the current claims-chat gate:** `access_level`/`source_group` are attached to chunks, but the claims search path currently enforces a role-to-`source_type` allow-list instead.
5. **Demo identity is not authentication:** the sidebar customer ID scopes customer chat and intake data, but this local demo has no login. Do not deploy it with real customer data without authenticated server-side identity and authorization.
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

There is no keyword-based triage. The supervisor reads the complete question once and returns a typed plan; Python validates and normalizes it before any worker runs. LangGraph dispatches selected worker agents in a fixed priority order. Each worker uses LangChain `create_agent` with one scoped tool, a fixed validated input, and a one-call limit. A writer agent produces the final response from collected results. The plan and natural-language answer can vary, but routing and data operations are bounded and predictable.

| Tool | Data source | What it does |
|---|---|---|
| `claim_lookup` | Seeded `claims.json` and registered claim rows | Finds claims by exact ID or extracted damage type |
| `rate_card_estimate` | Claims and `rate_card.json` | Loads estimate inputs from a claim ID or uses extracted damage, vehicle, and severity fields |
| `policy_lookup` | `policies.json` | Looks up policy dates, type, status, deductible, and insured value |
| `coverage_check` | `claims.json`, `policies.json`, `coverage_rules.json` | Applies deterministic date, cancellation, policy-type, and coverage-rule checks for a claim |
| `document_retrieval` | Indexed policy, SOP, and role-permitted historical PDFs in Chroma | Finds cited source passages for wording/procedure questions |

For example, the supervisor extracts `damage_type="fire_damage"` from “What is the policy number for fire damage?” and validates the plan. The claim worker agent invokes its claim-lookup tool against `claims.json`; the matching row contains `POLICY-5010`. For a coverage question, the plan selects claim lookup, coverage, and document retrieval; the supervisor dispatches those selected workers in fixed order and resumes after each result.

```mermaid
flowchart TD
    Q[Complete question] --> PLAN[Supervisor extracts + validates plan]
    PLAN --> C[Claim worker agent]
    C --> PLAN
    PLAN --> E[Rate-card worker agent]
    E --> PLAN
    PLAN --> P[Policy worker agent]
    P --> PLAN
    PLAN --> COVER[Coverage worker agent]
    COVER --> PLAN
    PLAN --> K[Document worker agent]
    K --> PLAN
    PLAN --> WRITE[Writer agent when queue is empty]
    C --> DATA[JSON / PDF tools]
    E --> DATA
    P --> DATA
    COVER --> DATA
    K --> DATA
    DATA --> STATE[Validated tool results]
    STATE --> WRITE
    WRITE --> A[Grounded answer and citations]
```

The supervisor uses an LLM for language understanding and field extraction, so its plan/text are not mathematically deterministic. Python validates the plan and fixes worker order before dispatch. Each LangChain worker can invoke only its one assigned tool once; it cannot choose other workers or tools. The application owns data lookup, coverage rules, rate calculation, and role-filtered retrieval. Estimates remain training-only, not personalized quotes.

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

The implementation is in `src/knowledge_hub/claims/assessment.py`. It loads a claim, checks rules, retrieves evidence, calculates an estimate, and pauses with a LangGraph interrupt. The reviewer choice is validated and recorded by `src/knowledge_hub/retrieve/reliability.py` in `data/knowledgehub_reviews.sqlite`. The original recommendation is retained separately from the later reviewer decision. FastAPI’s checkpoint is in process memory, so an API restart loses pending graph checkpoints even though completed review rows persist in SQLite.

### Where a bumper estimate comes from

```text
Question → LLM extracts claim_id or estimate fields
         → rate_card_estimate tool
         → rate_card.json: parts + labour hours × vehicle-class rate
         → severity multiplier → tax → indicative INR total
```

The shared calculator is `assessment.calculate_estimate(damage_type, vehicle_type, severity)`. For a moderate hatchback front bumper: part items total INR 20,500; 5 labour hours × INR 900/hour = INR 4,500; tax at 18% = INR 4,500; total = **INR 29,500**. This calculation does not apply policy coverage, deductibles, depreciation, contractor pricing, or repair authorization.

## Start points for exploring the code

1. Start with `scripts/streamlit_app.py` → `main()`; pages shown depend on whether the demo persona is Customer, Claims Officer, or Claims Reviewer.
2. Follow chat through `run_rag_agent()` → `api.chat()` → `chat_graph.answer_chat()`.
3. Follow role-based document filtering through `claims_service.search_claim_documents()`.
4. Inspect source inventory in `metadata/document_metadata.json`; read PDF ingestion in `scripts/ingest_claims_pack.py`.
5. Follow structured claim lookup and rule checks in `claims_data.py` and `claims_service.py`.
6. Follow review pause/resume in `assessment.py`, `api.py`, and `reliability.py`.

Related references: [documentation reading order](README.md), [business logic to technical map](business_logic_to_technical_map.md), [data-pack handling](../data/README.md), [architecture](ARCHITECTURE.md), [topic guide index](guides/README.md), and [local operating notes](release_guide.md).
