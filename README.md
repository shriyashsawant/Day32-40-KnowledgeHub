# KnowledgeHub: Day 32 to Day 40

This folder is a small, readable implementation of the RAG learning project that starts on Day 32 and is organized to grow through Day 40.

## Source of truth and scope

Days 38–39 contain local reliability and optional ADK learning examples. Day 40 provides a FastAPI-hosted LangGraph chat and claims-review workflow, with a Streamlit browser client. The day-by-day guide is in [docs/DAYS/README.md](docs/DAYS/README.md), and the technology rationale is in [docs/TECHNICAL_GUIDE.md](docs/TECHNICAL_GUIDE.md).

The updated Learnlytica Day 32 through Day 37 labs specify the first six increments. Day 32 loads, chunks, embeds, and persists documents. Day 33 adds grounded answers, dense/BM25 hybrid retrieval, rank fusion, and evaluation. Day 34 adds constrained multi-source retrieval, short session history, and a small source-backed graph. Day 35 adds typed tools, a bounded Gemini tool loop, and a compiled LangGraph workflow. Day 36 adds typed reducer state, a LangGraph tool loop, and bounded planning. Day 37 adds an offline three-worker team coordinated by a state-aware supervisor.

The lab also says to evolve an existing `insurance_llm` folder without renaming it. No `insurance_llm` folder was present in the local Desktop workspace, so this requested new folder is a standalone, organized implementation. Its `src/knowledge_hub/` package can be copied into the course repository when that repository is available.

Day 34's updated lab requires a small session history and a local graph proof of concept. They are not persistent memory or a production GraphRAG service. MCP and cross-encoder reranking are not included. Scope details are in `docs/ADVANCED_TOPICS.md`.

## Folder map

```text
Day32-40-KnowledgeHub/
├── .env.example              # Names of settings; no secrets
├── .gitignore                # Keeps secrets and generated data out of Git
├── pyproject.toml            # Python package and dependency list
├── README.md                 # Start here
├── src/knowledge_hub/        # Small, reusable implementation
├── notebooks/                # Guided experiments and exact Day 36/37 assignments
├── sample_docs/              # Customer examples and three metadata-tagged enterprise groups
├── data/                      # Cleaned synthetic claims pack and provenance note
├── scripts/                  # Simple command line entry points
├── tests/                    # Normal and edge-case checks
└── docs/                     # Day-by-day plan, architecture, and decisions
```

## Run it

```bash
brew install python@3.13
python3.13 -m pip install --user --break-system-packages -e .
```

This setup installs packages globally for the current user; it does not create a virtual environment. Copy `.env.example` to `.env` only if you need a starter file, then add your Gemini API key as `GOOGLE_API_KEY=...`. Never commit `.env`.

```bash
python3.13 -m scripts.ingest --path sample_docs --chunking recursive
python3.13 -m scripts.search --query "How long may a customer return an item?"
python3.13 -m scripts.ask --question "How long may a customer return an item?"
python3.13 -m scripts.ask --question "How long may a customer return an item?" --mode hybrid
HF_HOME=.cache/huggingface python3.13 -m scripts.evaluate --k 5
python3.13 -m scripts.day34_demo
python3.13 -m scripts.day35_demo --question "What does the policy say about support roles?"
python3.13 -m pytest -q
```

The Chroma data is written to `data/chroma/` and stays on the local machine. Re-running ingestion replaces the project's named collection so the sample command is repeatable.

Day 33 adds a grounded Gemini answer chain, BM25 keyword search, rank-based Reciprocal Rank Fusion (RRF), and retrieval evaluation. Run `python3.13 -m scripts.evaluate --answer-quality` for the separate Gemini answer-quality judge; that option makes extra model calls.

For PDFs, install the declared `pypdf` package; TXT and Markdown are supported directly. Unsupported or unreadable files are reported and skipped, and the final report lists failures.

Day 34 uses flat Markdown front matter for `source_group`, `document_type`, `effective_date`, `department`, and `access_level`. `metadata_search` combines constraints with AND and can also require an explicit allowed-group list. The local demo scope is fixed in application code; production authorization must come from the authenticated user and must not rely on a model-supplied filter.

Day 34 conversation history is an in-memory dictionary keyed by session ID and is intentionally lost when the process stops. It resolves simple follow-ups by adding the previous user question to the retrieval query while retaining the original question for answer generation. The graph is a small, hand-checked list of relationships with evidence and source paths; it demonstrates neighbors and shortest-path traversal without a graph database.

Day 35 defines Pydantic-validated tools for KnowledgeHub search, synthetic policy lookup, a deterministic coverage check, and arithmetic. Gemini proposes tool calls, while the application validates and executes only registered functions. `run_tool_assistant` limits the model loop to three steps by default and records the request, execution, and result. A separate LangGraph workflow shows typed state, nodes, a conditional branch, compilation, and invocation.

The Gemini tool-calling demonstration makes API calls when `scripts.day35_demo` runs. For offline checks, the tests use scripted model responses and do not call Gemini.

Day 36's `notebooks/day36_s01.ipynb` covers all three updated assignments. `day36_stateful.py` demonstrates typed state, message/tag reducers, scalar replacement, conditional ticket routes, and thread-scoped `MemorySaver` checkpoints. `day36_agent.py` binds two dataset-backed tools to a local model adapter, runs a real LangGraph `ToolNode` loop, and shows no-tool, one-tool, multi-step, unknown-claim, and step-limit cases. Its bounded planner validates allow-listed actions and step count before execution, records each step status, and compares the result with a fixed sequence. Both days use the fictional claims, policies, coverage rules, and agent scenarios in [data/README.md](data/README.md), sourced from the requested repository.

Day 37's `notebooks/day37_s01.ipynb` runs the deterministic Researcher, Analyst, and Writer with a Supervisor. It prints the ordered handoff transcript, streams node updates, proves the Researcher is skipped when facts are preloaded, and catches `GraphRecursionError` from a deliberately looping graph. It requires no API key and makes no network calls.

## Streamlit browser app

Build the claims-document vector index once (requires `GOOGLE_API_KEY`), then start the API and UI in separate terminals. Use **8001** by default here because another local service may already use 8000:

```bash
python3.13 -m scripts.ingest_claims_pack
python3.13 -m uvicorn knowledge_hub.day40_api:app --host 127.0.0.1 --port 8001
```

Port 8000 is also supported if it is free:

```bash
python3.13 -m uvicorn knowledge_hub.day40_api:app --host 127.0.0.1 --port 8000
```

```bash
python3.13 -m streamlit run scripts/day40_streamlit_app.py
```

If the API uses port 8000, set `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000` before launching Streamlit. The default is `http://127.0.0.1:8001`. Streamlit sends chat turns to FastAPI. FastAPI invokes the LangGraph chat graph, which routes the request and conditionally executes bound, typed tools. Policy/SOP/history PDFs are embedded in Chroma; structured JSON remains the source of truth for claim records, policy status, coverage rules, and estimates.

## Day 40 release commands

Rebuild the clean motor-claims Chroma collection: `python3.13 -m scripts.ingest_claims_pack`\
Run the end-to-end CLM-1004 review pause/resume demo: `python3.13 -m scripts.day40_release_demo`\
Run the 20-question and tool/workflow/reliability scorecards: `python3.13 -m scripts.day40_release_check`\
Start the local HTTP API: `python3.13 -m uvicorn knowledge_hub.day40_api:app --host 127.0.0.1 --port 8001`

The API exposes /health, /chat, /knowledge/search, /claims/{claim_id}/preliminary-assessment, /reviews/{review_id}/decision, and /cases/{claim_id}/audit. It has no authentication and is only for local synthetic-data learning.

## Day 32 walkthrough

1. Put source files under `sample_docs/` or pass another directory to the ingest command.
2. The loader reads PDF, TXT, and Markdown files and adds a source ID and page number where available.
3. The selected splitter creates overlapping chunks and copies each source's metadata to every chunk.
4. Gemini turns each final chunk into one vector.
5. Chroma saves text, metadata, vectors, and its local index to disk.
6. The script opens the same collection again and performs a sample retrieval as a persistence check.
7. The search command embeds a query with the same model and prints the retrieved passage, source, page, and distance.

```mermaid
flowchart TD
    A[PDF / TXT / Markdown] --> B[Load documents]
    B --> C[Normalize source and page metadata]
    C --> D[Split into overlapping chunks]
    D --> E[Gemini document embeddings]
    E --> F[Persistent Chroma collection]
    F --> G[Reopen collection]
    G --> H[Embed search query]
    H --> I[Similarity search]
    I --> J[Passage plus source and page]
```

The implementation is deliberately split into short functions. Each executable Python line in `src/` and `scripts/` has a nearby comment explaining its role.

