# KnowledgeHub

A small document-search and synthetic claims-review application. Customers can file fictional claim requests, Claims Officers can review intake and register claims for assessment, and Claims Reviewers can make a recorded review decision. All data is fictional and intended for training.

## Start with one claim

Read the [five-minute SME walkthrough](docs/SME_WALKTHROUGH.md) for the demo, code map and suggested improvements. From the repository root with Python 3.11 or newer, run the offline example without a model key or index.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m scripts.explain_claim CLM-1001
```

## Run locally

After the setup above, set `GOOGLE_API_KEY` in your environment or local `.env` file. Activate the environment and build the PDF index once:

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

## When does chat use Gemini?

Python checks for explicit commands first. Try these with the Claims Officer persona.

| Example | How it works | Model calls |
|---|---|---|
| `list claims`, `CLM-1001`, `show POLICY-5001` | Read visible records | 0 |
| `check coverage for CLM-1005` | Compare dates and coverage rules | 0 |
| `estimate repair cost for CLM-1001` | Apply the rate card | 0 |
| `estimate front bumper for a hatchback` | Use moderate severity | 0 |
| `search accident photographs` | Show role-filtered PDF excerpts by keyword | 0 |
| `Explain the difference between these two policies` | Gemini can call tools and compose an answer | 1 or more |

Use `./run.sh` after dependency installation to try local commands without an index or key.
Open-ended chat and indexed semantic search require Gemini. Indexed search also uses
query embeddings. Streamlit labels new answers with the route used. SQLite keeps
the transcript. Every 20 new messages, Python retains the last 12 claim or policy
ID mentions alongside the 20 recent messages for follow-ups. Older preferences
and details may need to be repeated. Assessment checkpoints use a separate database.

## Other useful commands

```bash
python -m pytest -q
```

## Project layout

- `src/knowledge_hub/` — retrieval, chat, API, and claims workflow
- `scripts/` — ingestion, demos, and frontend entry point
- `data/` — fictional structured claims data
- `docs/` — setup, architecture, and topic guides

Start with the [documentation index](docs/README.md) for a recommended reading order, business-to-technical map, architecture, and feature guides.

The local API has no authentication. Do not expose it publicly or use it with real claims or personal data.
