# Claims review workflow

## Goal

Connect customer claim intake, officer screening/registration, policy rules, evidence retrieval, a simple estimate, a preliminary report, and a human decision.

## What was implemented

`assessment.py` runs a typed LangGraph workflow over the synthetic claims pack. It looks up a claim, checks coverage, retrieves source passages, calculates a fixed estimate, writes a preliminary report, creates a review request, then pauses. A reviewer chooses approve, override, or request more information; the workflow resumes and saves the decision audit.

Customers file a request from the Streamlit File a claim page. Claims Officers inspect the reported policy/evidence and either register it for assessment or request more information. Registered requests receive a claim ID and enter the same assessment workflow. Claims Reviewers see Chat, Review, and History; officers see Chat, Claims, and Claim intake; customers see Chat and File a claim.

## Why

This feature is separate from the chat orchestration. It shows how a fixed LangGraph assessment workflow passes structured results from one step to another and pauses for a person to decide.

## Whole flow

```mermaid
flowchart TD
    CUSTOMER[Customer files request] --> OFFICER[Officer checks policy + evidence]
    OFFICER -->|register| A[Load registered claim]
    OFFICER -->|more information| CUSTOMER
    A --> B[Check policy]
    B --> C[Search cited evidence]
    C --> D[Calculate sample estimate]
    D --> E[Show preliminary report]
    E --> F[Pause for reviewer]
    F --> G{Reviewer choice}
    G -->|Approve| H[Save decision]
    G -->|Override| H
    G -->|Request information| H
    H --> I[Resume and show audit history]
```

## Run the local application

```bash
python -m uvicorn knowledge_hub.api.api:app --host 127.0.0.1 --port 8001
```

In a second terminal, run `python -m streamlit run scripts/streamlit_app.py` and open the Streamlit URL. The reviewer persona can open Review and History.

The API can listen on port 8000 or 8001. Streamlit defaults to port 8001; if using 8000, set `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000` when launching Streamlit.

## Run checks and terminal version

```bash
python -m pytest -q
```

The current test suite covers the supported assessment and review flow. The former standalone assessment demo and release-scorecard scripts were removed in the refactor.

## What to check

The first report status is `preliminary_only`. The graph pauses until review is supplied. After saving a decision, the final status and SQLite audit trail appear. The rate-card result is indicative only and does not authorize repairs or settlement.

The History page lists assessment requests as well as decisions. A request with no decision means a report was prepared but no reviewer outcome was saved; these entries remain visible as audit history.

## Keep in mind

The data is synthetic. The API has no login, the API stores graph checkpoints in the shared SQLite database, and the SQLite audit is local. Keep the server on localhost. These choices keep the classroom example short; they are not production security or durability features.
