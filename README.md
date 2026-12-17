# KnowledgeHub

A small document-search and synthetic claims-review application. Customers can file fictional claim requests, Claims Officers can review intake and register claims for assessment, and Claims Reviewers can make a recorded review decision. All data is fictional and intended for training.

## Start with one claim

Read the [five-minute SME walkthrough](docs/SME_WALKTHROUGH.md) for the demo, code map and verification steps. From the repository root with Python 3.11 or newer, run the offline example without a model key or index.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m scripts.explain_claim CLM-1001
```

## Run locally

Set `GOOGLE_API_KEY` in your environment or local `.env` for chat. Build the PDF index once for document search.

```bash
. .venv/bin/activate
python -m scripts.ingest_claims_pack
```

Start both the backend and frontend together:

```bash
./run.sh
```

Press **Ctrl+C** in that terminal to stop both.

To run them separately instead, use two terminals:

```bash
./.venv/bin/python -m uvicorn knowledge_hub.api.api:app --host 127.0.0.1 --port 8001
```

```bash
./.venv/bin/python -m streamlit run scripts/streamlit_app.py
```

Open the URL printed by Streamlit. It connects to `http://127.0.0.1:8001` by default. The API also supports port 8000 when available:

```bash
python -m uvicorn knowledge_hub.api.api:app --host 127.0.0.1 --port 8000
KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000 python -m streamlit run scripts/streamlit_app.py
```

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
python -m scripts.evaluate_claims
python -m pytest -q
```

## Project layout

- `src/knowledge_hub/` — retrieval, chat, API, and claims workflow
- `scripts/` — ingestion, demos, and frontend entry point
- `data/` — fictional structured claims data
- `docs/` — setup, architecture, and topic guides

Start with the [documentation index](docs/README.md) for a recommended reading order, business-to-technical map, architecture, and feature guides.

The local API has no authentication. Do not expose it publicly or use it with real claims or personal data.
