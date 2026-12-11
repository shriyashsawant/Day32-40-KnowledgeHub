# Business logic to technical map

This guide follows a claim from a user's question through the business action, application component, and data source. The personas and records are training examples only.

## Business capabilities at a glance

| Business need | Persona / screen | What the application does | Technical implementation | Source of truth |
|---|---|---|---|---|
| File a claim | Customer / File a claim | Submit policy, date, vehicle, damage, claimed amount, description, and available-evidence checklist | `render_file_claim_page()` → `submit_claim()` | `data/knowledgehub_intake.sqlite` |
| Triage submitted claim | Claims Officer / Claim intake | Inspect details, show deterministic policy-period/coverage flags and evidence gaps; manually register or request more information | `render_intake_page()` → `lookup_policy_coverage()` and officer action | Policy/rule JSON plus intake SQLite |
| Update returned request | Customer / File a claim | Correct details or add evidence after an officer requests information | `submit_claim(submission_id=...)` | Same intake SQLite request |
| Register for assessment | Claims Officer / Claim intake | Assign a `CLM-xxxx` ID and make the checked request available to the existing claim workflow | `register_submission()`; registered rows are adapted by `claims_data.get_claim()` | Intake SQLite; seeded `claims.json` remains unchanged |
| Ask about claim facts | Claims Officer / Chat | Find a sample claim by ID or damage label and explain its linked facts | Supervisor plan → `claim_lookup` worker → `_claim_lookup()` | `structured_data/claims.json` |
| Inspect a sample claim | Claims Officer / Claims | Show claim fields, policy link, evidence, coverage result, and indicative estimate | `render_claims_page()` calls claim, coverage, and estimate services | Claims, policies, coverage rules, and rate-card JSON |
| Estimate repair cost | Claims Officer / Chat or Claims | Calculate an indicative training estimate | `rate_card_estimate` worker → `_rate_card_estimate()` → `calculate_estimate()` | `structured_data/rate_card.json` and, when supplied, claims JSON |
| Check a policy record | Chat | Return exact policy dates, type, status, deductible, and insured value | `policy_lookup` worker → `_policy_lookup()` | `structured_data/policies.json` |
| Check coverage | Chat or Claims | Apply date, cancellation, policy-type, and damage rules | `coverage_check` worker / `lookup_policy_coverage()` | Claims, policies, `coverage_rules.json` |
| Find wording or procedure | Customer / Officer / Reviewer Chat | Retrieve relevant policy or SOP passages with citations; reviewers can also search historical claim examples | `document_retrieval` worker → `search_claim_documents()` → hybrid retrieval | Indexed PDFs in Chroma |
| Prepare a case for human review | Claims Reviewer / Review | Build a preliminary report, then pause for a reviewer decision | `assessment.py` LangGraph, `MemorySaver`, review interrupt | JSON data, retrieved evidence, SQLite review ledger |
| Inspect review history | Claims Reviewer / History | Display prepared review requests and any decisions recorded for a synthetic claim | `review_audit_for_claim()` and Streamlit history page | `data/knowledgehub_reviews.sqlite` |

## Chat: intent to answer

```mermaid
flowchart LR
    CUSTOMER[Customer form] --> INTAKE[(Intake SQLite)]
    OFFICER[Officer checks policy + evidence] --> INTAKE
    OFFICER -->|register| CLAIM[Registered CLM ID]
    CLAIM --> ASSESS[Existing assessment graph]
    ASSESS --> REVIEW[Reviewer decision]
    U[Chat question] --> API[FastAPI /chat]
    API --> SUP[Supervisor: structured intent extraction]
    SUP --> VALIDATE[Python: normalize, validate, add dependencies]
    VALIDATE --> QUEUE[Fixed-priority selected-worker queue]
    QUEUE --> WORKER[LangGraph dispatches next worker]
    WORKER --> AGENT[LangChain create_agent]
    AGENT --> TOOL[One input-bound Python tool]
    TOOL --> RESULT[Tool result in shared graph state]
    RESULT --> SUP
    SUP -->|queue empty| WRITER[Writer LLM]
    WRITER --> CITATIONS[Application adds actual source citations]
    CITATIONS --> API
```

The supervisor extracts a typed `RequestPlan`; it does not directly execute data operations. Python validates allowed actions, IDs, and required fields before workers are dispatched. Dependencies are added deterministically—for example, a policy lookup by claim ID needs claim lookup first.

LangGraph state is shared between the supervisor and worker nodes. It contains the plan, pending and completed worker names, persona, messages, and accumulated `tool_results`. Each LangChain worker has its own internal agent/tool messages; the graph copies the returned tool result into shared `tool_results` before handing control back to the supervisor.

For “What is the policy number for fire damage?”, the supervisor can select claim lookup and policy lookup. The fixed queue runs claim lookup first; it finds `CLM-1010` and `POLICY-5010`. Policy lookup then reads the linked policy record. The writer summarizes the results, and the application derives citations from the records actually returned.

The graph and data operations are bounded and predictable, but the LLM's extracted intent and final wording are not guaranteed to be identical on every run. Each worker exposes only one tool and middleware limits it to one call.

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

This workflow is separate from the chat worker graph. It prepares evidence and a preliminary recommendation; it does not create or edit claims, authorize repairs, settle a claim, or make a final coverage decision. A reviewer decision is recorded separately from the original recommendation.

## Business terminology and code

| Business term | Meaning in this demo | Code / state |
|---|---|---|
| Customer | Asks general policy and procedure questions | `customer` persona; Chat page |
| Claims Officer | Screens submissions, checks evidence and sample policy results, registers for assessment, and inspects claims | `claims_officer`; Chat, Claims, and Claim intake pages |
| Claims Reviewer | Checks the preliminary work and records a review outcome | `claims_reviewer`; Chat, Review, and History pages |
| Claim lookup | Find a seeded or officer-registered claim by ID or normalized damage label | `claim_lookup` action and tool |
| Triage / intent | LLM converts the question to allowed actions and extracted fields | `RequestPlan`, `_extract_request()`, `_validate_plan()` |
| Supervisor | Validates plan, selects next worker, and resumes after the result | `_supervisor()`, `_dispatch()`, LangGraph state |
| Worker | One bounded business capability with its own scoped tool | `_run_worker()`, `_worker_function()` |
| Preliminary assessment | Structured, non-final report before human review | `AssessmentState.report`, `specialist_report_node()` |
| Review decision | Human-supplied outcome and reason | `reviewer_decision`, `record_review_decision()` |

## Current boundaries

- The three role labels are demo personas, not authenticated identities or secure authorization.
- UI page visibility and document-source filtering are not complete authorization. Structured chat tools are not individually restricted by persona; the API must remain local and synthetic-data-only.
- Claim records are synthetic and read-only in the UI.
- Historical claim PDFs are included only in reviewer document retrieval; other API/tool protections are not production-grade.
- Estimates are illustrative rate-card calculations, not quotes, payments, or repair authorization.
- See [Project, data, roles, and access](project_roles_data_and_access.md) and [Scope and boundaries](ADVANCED_TOPICS.md) for limitations.
