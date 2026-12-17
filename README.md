# KnowledgeHub

A small document-search and synthetic claims-review application. Customers can file fictional claim requests, Claims Officers can review intake and register claims for assessment, and Claims Reviewers can make a recorded review decision. All data is fictional and intended for training.

## Start with one claim

Read the [five-minute SME walkthrough](docs/SME_WALKTHROUGH.md) for the demo, code map and verification steps. From the repository root with Python 3.11 or newer, run the offline example without a model key or index.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m backend.scripts.explain_claim CLM-1001
```

## Run locally

Set `GOOGLE_API_KEY` in your environment or local `.env` for chat. Build the PDF index once for document search.

```bash
. .venv/bin/activate
python -m backend.scripts.ingest_claims_pack
```

Start both the backend and frontend together:

```bash
./run.sh
```

Press **Ctrl+C** in that terminal to stop both.

Open the URL printed by Streamlit. It connects to the local API at
`http://127.0.0.1:8001`. Use `./run.sh` as the single supported app startup
command so both services receive the correct backend and frontend import paths.

## How chat works

Every chat message goes to Gemini. The model can reply directly or request tools for claim lookup, policy lookup, coverage, repair estimates or document search. Python checks the customer scope and runs the tools. Gemini then explains the result.

```text
Streamlit → POST /chat → load history → Gemini → reply → save in SQLite
                                           ↕
                                      Python tools
```

FastAPI stores each question and answer once. It passes the full conversation to Gemini on the next turn. Reuse the returned `session_id` for follow-ups. Long conversations cost more and can exceed the model context limit.

Without a key, use the offline demo, file a claim or review it with keyword evidence. Chat requires a key. See [how tool selection works](docs/guides/local_tool_routing.md).

## Verification

Run the [20-question claims benchmark](docs/evaluation.md) offline and the regression suite.

```bash
python -m backend.scripts.evaluate_claims
python -m pytest -q
```

## Project layout

- `backend/src/knowledge_hub/` — API, chat, retrieval, persistence, and claims workflow
- `backend/scripts/` — ingestion, evaluation, and offline demo commands
- `frontend/` — Streamlit entry point and page modules
- `tests/` — regression suite
- `data/` — fictional structured claims data and local indexes
- `docs/` — setup, architecture, and topic guides

Start with the [documentation index](docs/README.md) for a recommended reading order, business-to-technical map, architecture, and feature guides.

The local API has no authentication. Do not expose it publicly or use it with real claims or personal data.
