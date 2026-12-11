# KnowledgeHub

A small document-search and synthetic claims-review application. All claim data is fictional and intended for training.

## Run locally

Install the project dependencies and set `GOOGLE_API_KEY` in your environment. Build the PDF index once:

```bash
python -m pip install -e .
python -m scripts.ingest_claims_pack
```

Start the backend and frontend in separate terminals:

```bash
python -m uvicorn knowledge_hub.api:app --host 127.0.0.1 --port 8001
```

```bash
python -m streamlit run scripts/streamlit_app.py
```

Open the URL printed by Streamlit. It connects to `http://127.0.0.1:8001` by default. The API also supports port 8000 when available:

```bash
python -m uvicorn knowledge_hub.api:app --host 127.0.0.1 --port 8000
KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000 python -m streamlit run scripts/streamlit_app.py
```

## Other useful commands

```bash
python -m scripts.assessment_demo
python -m scripts.release_checks
python -m pytest -q
```

## Project layout

- `src/knowledge_hub/` — retrieval, chat, API, and claims workflow
- `scripts/` — ingestion, demos, and frontend entry point
- `data/` — fictional structured claims data
- `sample_docs/` — sample source documents
- `notebooks/` — guided experiments
- `docs/` — setup, architecture, and topic guides

Start with the [documentation index](docs/README.md) for a recommended reading order, business-to-technical map, architecture, and feature guides.

The local API has no authentication. Do not expose it publicly or use it with real claims or personal data.
