# Day 40 — Run the whole claim and review demo

## Goal

Connect claim lookup, policy rules, evidence retrieval, a simple estimate, a preliminary report, and a human decision in one easy-to-follow demo.

## What was implemented

`day40_release.py` runs a typed LangGraph workflow over the synthetic claims pack. It looks up a claim, checks coverage, retrieves source passages, calculates a fixed estimate, writes a preliminary report, creates a review request, then pauses. A reviewer chooses approve, override, or request more information; the workflow resumes and saves the decision audit.

`day40_api.py` exposes this flow as a local web API. `static/index.html` is a single plain HTML/CSS/JavaScript page served at `/`. It has three sections: prepare a claim report, record the review decision, and view case history. There is no frontend framework, build command, or separate web server.

## Why

The previous days teach individual pieces. This final example shows how those pieces pass data from one step to another and where a person makes the decision. The browser page makes the pause/resume path visible without requiring API software.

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
python3.13 -m uvicorn knowledge_hub.day40_api:app --host 127.0.0.1 --port 8001
```

In a second terminal, run `python3.13 -m streamlit run scripts/day40_streamlit_app.py` and open the Streamlit URL. The browser sends chat requests to FastAPI and can also open the Claims, Review, and History pages.

The API can listen on port 8000 or 8001. Streamlit defaults to port 8001; if using 8000, set `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000` when launching Streamlit.

## Run checks and terminal version

```bash
python3.13 -m scripts.day40_release_demo
python3.13 -m scripts.day40_release_check
python3.13 -m pytest -q
```

The release checker covers 20 retrieval questions, 10 tool cases, 8 routing cases, 3 review branches, and 5 reliability cases. Its retrieval metric is a deterministic lexical baseline, not a quality score for generated answers.

## What to check

The first report status is `preliminary_only`. The graph pauses until review is supplied. After saving a decision, the final status and SQLite audit trail appear. The rate-card result is indicative only and does not authorize repairs or settlement.

## Keep in mind

The data is synthetic. The API has no login, the graph checkpoint is in memory, and the SQLite audit is local. Keep the server on localhost. These choices keep the classroom example short; they are not production security or durability features.
