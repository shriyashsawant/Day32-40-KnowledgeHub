# Business logic to technical map

This guide follows a claim from a user's question through the business action, application component, and data source. The personas and records are training examples only.

## Business capabilities at a glance

| Business need | Persona / screen | What the application does | Technical implementation | Source of truth |
|---|---|---|---|---|
| File a claim | Customer / File a claim | Submit policy, date, vehicle, damage, claimed amount, description, and available-evidence checklist | `ui/intake.py:render_file_claim_page()` → `submit_claim()` | `claim_submissions` in `data/knowledgehub.sqlite` |
| Triage submitted claim | Claims Officer / Claim intake | Inspect details, show deterministic policy-period/coverage flags and evidence gaps; manually register or request more information | `ui/intake.py:render_intake_page()` → `lookup_policy_coverage()` and officer action | Policy/rule JSON plus intake table in shared SQLite |
| Update returned request | Customer / File a claim | Correct details or add evidence after an officer requests information | `submit_claim(submission_id=...)` | Same intake SQLite request |
| Register for assessment | Claims Officer / Claim intake | Assign a `CLM-xxxx` ID and make the checked request available to the existing claim workflow | `register_submission()`; registered rows are adapted by `claims_data.get_claim()` | Intake table in shared SQLite; seeded `claims.json` remains unchanged |
| Ask about claim facts | Claims Officer / Chat | Find a sample claim by ID or damage label and explain its linked facts | Gemini → `lookup_claims` → `_claim_lookup()` | Seeded claims JSON and registered claim rows in SQLite |
| Inspect a sample claim | Claims Officer / Claims | Show claim fields, policy link, evidence, coverage result, and indicative estimate | `ui/claims.py:render_claims_page()` calls claim, coverage, and estimate services | Claims, policies, coverage rules, and rate-card JSON |
| Estimate repair cost | Claims Officer / Chat or Claims | Calculate an indicative training estimate | `estimate_repair_cost` → `_rate_card_estimate()` → `calculate_estimate()` | `structured_data/rate_card.json` and, when supplied, claims JSON/SQLite |
| Check a policy record | Chat | Return exact policy dates, type, status, deductible, and insured value when identified | `lookup_policy` → `_policy_lookup()` | `structured_data/policies.json` |
| Ask general coverage | Chat | Explain applicable policy wording for a described situation without requiring a claim ID | `search_policy_documents` → `search_claim_documents()` → hybrid retrieval | Indexed policy PDFs in Chroma |
| Check claim-specific coverage | Chat or Claims | Apply date, cancellation, policy-type, and damage rules for an identified claim | `check_claim_coverage` → `_coverage_check()` / `lookup_policy_coverage()` | Claims, policies, `coverage_rules.json` |
| Find wording or procedure | Customer / Officer / Reviewer Chat | Retrieve relevant policy or SOP passages with citations; reviewers can also search historical claim examples | `search_policy_documents` → `search_claim_documents()` → hybrid retrieval | Indexed PDFs in Chroma |
| Prepare a case for human review | Claims Reviewer / Review | Build a preliminary report, then pause for a reviewer decision | `assessment.py` LangGraph, SQLite `SqliteSaver`, review interrupt | JSON data, retrieved evidence, SQLite review ledger |
| Inspect review history | Claims Reviewer / History | Display prepared review requests and any decisions recorded for a synthetic claim | `review_audit_for_claim()` and Streamlit history page | Review tables in `data/knowledgehub.sqlite` |

## Chat: tool selection to answer

```mermaid
flowchart LR
    CUSTOMER[Customer form] --> INTAKE[(Shared SQLite)]
    OFFICER[Officer checks policy + evidence] --> INTAKE
    OFFICER -->|register| CLAIM[Registered CLM ID]
    CLAIM --> ASSESS[Existing assessment graph]
    ASSESS --> REVIEW[Reviewer decision]
    U[Chat question] --> API[FastAPI /chat]
    API --> AGENT[Gemini with bound tools]
    AGENT --> TOOL[ToolNode: deterministic Python tools]
    TOOL --> RESULT[ToolMessage added with reducer]
    RESULT --> AGENT
    AGENT --> ANSWER[Grounded answer]
    ANSWER --> CITATIONS[Application adds actual source citations]
    CITATIONS --> API
```

The LLM chooses among bound tools but does not directly access files or databases. The message reducer preserves turn/tool messages while Python tools perform data operations and validation.

Chat uses a single small LangGraph agent loop, not a supervisor with nested worker agents. State is a message list using `add_messages`.

For a general question such as “My car's front bumper is damaged—what policy covers it?”, the agent can use policy-document retrieval and explain general wording without asking for a claim ID. A claim-specific coverage check requires an identified claim.

Python tool operations are deterministic, but tool selection and final wording are not guaranteed to be identical on every run.

## Claims review: business decision stays human

```mermaid
flowchart LR
    OFFICER[Claim facts] --> LOAD[Load synthetic claim]
    LOAD --> COVERAGE[Apply deterministic coverage rules]
    COVERAGE --> EVIDENCE[Retrieve policy and SOP evidence]
    EVIDENCE --> ESTIMATE[Calculate indicative rate-card estimate]
    ESTIMATE --> REPORT[Prepare preliminary report]
    REPORT --> PAUSE[Pause for human reviewer]
    PAUSE --> DECISION[Approve / override / request information]
    DECISION --> AUDIT[(SQLite audit ledger)]
```

This workflow is separate from chat. It prepares evidence and a preliminary recommendation; it does not create or edit claims, authorize repairs, settle a claim, or make a final coverage decision. A reviewer decision is recorded separately from the original recommendation.

## Business terminology and code

| Business term | Meaning in this demo | Code / state |
|---|---|---|
| Customer | Asks general policy and procedure questions | `customer` persona; Chat page |
| Claims Officer | Screens submissions, checks evidence and sample policy results, registers for assessment, and inspects claims | `claims_officer`; Chat, Claims, and Claim intake pages |
| Claims Reviewer | Checks the preliminary work and records a review outcome | `claims_reviewer`; Chat, Review, and History pages |
| Claim lookup | Find a seeded or officer-registered claim by ID or normalized damage label | `lookup_claims` bound tool |
| Chat agent | Chooses bound tools from the question and conversation context | `build_chat_graph()`, `MessagesState` |
| Tool dispatch | LangGraph runs deterministic functions and appends tool messages | `build_tools()`, `ToolNode`, `add_messages` |
| Preliminary assessment | Structured, non-final report before human review | `AssessmentState.report`, `specialist_report_node()` |
| Review decision | Human-supplied outcome and reason | `reviewer_decision`, `record_review_decision()` |

## Current boundaries

- The three role labels are demo personas, not authenticated identities or secure authorization.
- UI page visibility and document-source filtering are not complete authorization. Structured chat tools are not individually restricted by persona; the API must remain local and synthetic-data-only.
- Claim records are synthetic and read-only in the UI.
- Historical claim PDFs are included only in reviewer document retrieval; other API/tool protections are not production-grade.
- Estimates are illustrative rate-card calculations, not quotes, payments, or repair authorization.
- See [Project, data, roles, and access](project_roles_data_and_access.md) and [Scope and boundaries](ADVANCED_TOPICS.md) for limitations.
