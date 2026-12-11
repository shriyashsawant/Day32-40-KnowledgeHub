# Claims review workflow

## Goal

Connect claim lookup, policy rules, evidence retrieval, a simple estimate, a preliminary report, and a human decision in one easy-to-follow demo.

## What was implemented

`assessment.py` runs a typed LangGraph workflow over the synthetic claims pack. It looks up a claim, checks coverage, retrieves source passages, calculates a fixed estimate, writes a preliminary report, creates a review request, then pauses. A reviewer chooses approve, override, or request more information; the workflow resumes and saves the decision audit.

The current UI is `scripts/streamlit_app.py`. Claims Reviewers see Chat, Review, and History; Claims Officers see Chat and Claims; Customers see Chat. The reviewer screen prepares the report and records a decision through the LangGraph workflow.

## Why

This feature is separate from the supervisor/worker chat graph. It shows how a fixed assessment workflow passes structured results from one step to another and pauses for a person to decide.

## Whole flow

```mermaid
flowchart TD
    A[Choose synthetic claim] --> B[Check policy]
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
python -m uvicorn knowledge_hub.api:app --host 127.0.0.1 --port 8001
```

In a second terminal, run `python -m streamlit run scripts/streamlit_app.py` and open the Streamlit URL. The reviewer persona can open Review and History.

The API can listen on port 8000 or 8001. Streamlit defaults to port 8001; if using 8000, set `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000` when launching Streamlit.

## Run checks and terminal version

```bash
python -m scripts.assessment_demo
python -m scripts.release_checks
python -m pytest -q
```

The release checker covers 20 retrieval questions, 10 tool cases, 8 routing cases, 3 review branches, and 5 reliability cases. Its retrieval metric is a deterministic lexical baseline, not a quality score for generated answers.

## What to check

The first report status is `preliminary_only`. The graph pauses until review is supplied. After saving a decision, the final status and SQLite audit trail appear. The rate-card result is indicative only and does not authorize repairs or settlement.

The History page lists assessment requests as well as decisions. A request with no decision means a report was prepared but no reviewer outcome was saved; these entries remain visible as audit history.

## Keep in mind

The data is synthetic. The API has no login, the graph checkpoint is in memory, and the SQLite audit is local. Keep the server on localhost. These choices keep the classroom example short; they are not production security or durability features.
