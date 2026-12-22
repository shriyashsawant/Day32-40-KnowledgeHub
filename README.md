# KnowledgeHub

A training application for motor insurance claims and policy document search. Customers can file fictional claim requests, Claims Officers can review intake and register claims for assessment, and Claims Reviewers can make a recorded review decision. All data is fictional and intended for training.

## Start with one claim

Start with the [client overview](docs/KnowledgeHub_Client_Overview.pdf) or the [five-minute walkthrough](docs/SME_WALKTHROUGH.md). Page 3 links to the [architecture guide](docs/ARCHITECTURE.md). Pages 6–8 explain how the assessment produces a suggested action and waits for a reviewer.

For an interactive view, open [architecture.html](docs/architecture.html) from a local checkout. Choose **System**, **Claim journey**, **Assessment**, **Chat** or **Document search**. Hover over a step to trace its connections. Select it to open the source on GitHub, or enable **Local files** to use the checkout.

Run the offline example from the repository root with Python 3.11 or newer. It needs no model key or index.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
export PYTHONPATH="$PWD/backend/src${PYTHONPATH:+:$PYTHONPATH}"
.venv/bin/python -m backend.scripts.explain_claim CLM-1001
```

## Run locally

Set `GOOGLE_API_KEY` in your environment or local `.env` for chat. Build the PDF index once for document search. The index uses `RecursiveCharacterTextSplitter` with 700-character chunks and a 100-character overlap by default. Rebuild it after changing `CHUNK_SIZE`, `CHUNK_OVERLAP` or the embedding model.
Sign in with `officer` / `officer`, `reviewer` / `reviewer`, or `customer` / `customer`.
The API issues an eight-hour JWT after login and checks it on chat, search, assessment,
review, and audit requests. The reviewer account alone can submit review decisions.

```bash
. .venv/bin/activate
python -m backend.scripts.ingest_claims_pack
```

Start both the backend and frontend together:

```bash
./run.sh
```

Open [Swagger UI](http://127.0.0.1:8001/docs) for the interactive API. The backend also redirects `/` and `/swagger` to the same local page. Use **POST /auth/login** with a demo account, then paste the returned `access_token` into **Authorize**. Swagger loads its scripts and styles directly from the backend.

Press **Ctrl+C** in that terminal to stop both.

Open the URL printed by Streamlit. It connects to the local API at
`http://127.0.0.1:8001`. Use `./run.sh` as the single supported app startup
command so both services receive the correct backend and frontend import paths.
Streamlit sends SQLite-backed reads and writes to FastAPI with the signed-in JWT; it does not import database services.
In **File a claim**, the selected demo customer profile shows only its mapped sample policies; the vehicle type is taken from the selected policy and checked again by the API.

## How chat works

Every chat message goes to Gemini. The model can reply directly or request tools for claim lookup, policy lookup, coverage, repair estimates or document search. Python checks the customer scope and runs the tools. Gemini then explains the result.

```text
Streamlit → POST /chat → load history → Gemini → reply → save in SQLite
                                           ↕
                                      Python tools
```

FastAPI stores each question and answer once. It passes the full conversation to Gemini on the next turn. Reuse the returned `session_id` for follow-ups. Long conversations cost more and can exceed the model context limit.

Without a key, use the offline demo, file a claim or review it with keyword evidence. Chat requires a key. See [how tool selection works](docs/ARCHITECTURE.md#6-chat-agent-context-and-tools).

## Verification

Run the [evaluation guides](docs/evaluation.md) for retrieval, RAGAS generation, FinOps, pipeline, and access checks. The 20-question keyword benchmark and regression suite run offline.

```bash
python -m pip install -e '.[dev]'
python -m backend.scripts.evaluate_claims
python -m pytest -q
```

The optional RAGAS answer checks and their model costs are documented in the [generation evaluation guide](docs/evaluation/generation.md).

## Where to find the two graphs

Open **Overview** to see claims by status and damage type. The customer dashboard uses the selected customer ID. Officers see the full intake and claim list. Reviewers see only claims awaiting a decision in Overview and Review. History and reviewer chat lookups are limited to claims sent for review.

| Follow this flow | Start here | Continue here |
|---|---|---|
| Chat with Gemini | [Chat agent](backend/src/knowledge_hub/chat/chat_agent.py) | [Chat graph](backend/src/knowledge_hub/chat/chat_graph.py) loops between Gemini and [tools](backend/src/knowledge_hub/chat/chat_tools.py) |
| Answer from documents | [Claims RAG](backend/src/knowledge_hub/retrieve/claims_rag.py) | [Hybrid search](backend/src/knowledge_hub/retrieve/hybrid_search.py) combines Chroma and BM25. The chat agent uses the cited passages to answer. |
| Prepare an assessment | [Assessment graph](backend/src/knowledge_hub/claims/assessment_graph.py) | The workflow checks coverage, evidence and repair costs, then suggests a concrete next step. An optional Gemini comparison uses the linked policy wording. |
| Review the decision | [Report and review nodes](backend/src/knowledge_hub/claims/assessment_nodes.py) | [Reviewer screen](frontend/ui/review.py) and [decision ledger](backend/src/knowledge_hub/data/reviews.py) |

In **Review**, open a pending report to see the suggested action, applicable rule and evidence requirements. A conditional police report is listed separately. The reviewer must choose a decision explicitly. Opening or refreshing a review retries a previously unavailable Gemini advisory when configured. The refreshed advisory is shown in the current session and leaves the original assessment and decision history unchanged.

Gemini compares the claim with retrieved policy pages without seeing the coverage result. A conflict prompts the reviewer to resolve the discrepancy. An unclear match prompts a check of the full wording. Missing evidence, incomplete checks and coverage exclusions take priority. A consistent match leaves the original recommendation in place. Every claim still needs a reviewer decision.

The generation benchmark uses `retrieve/rag.py` to answer questions from the retrieved claims passages. The live chat enters document search through `search_policy_documents()` in `chat_tools.py`.

## Project layout

- `backend/src/knowledge_hub/` — API, chat, retrieval, persistence, and claims workflow
- `backend/scripts/` — ingestion, evaluation, and offline demo commands
- `frontend/` — Streamlit entry point and page modules
- `tests/` — regression suite
- `data/` — fictional structured claims data and local indexes
- `docs/` — SME presentation, demo notes, [architecture and code map](docs/ARCHITECTURE.md), and [evaluation](docs/evaluation.md)

The [presentation source](docs/client_overview.html) and interactive explorer use the same [diagram definitions](docs/diagrams.js). Keep these files together. After editing a diagram, check both views, then print the presentation in Chrome at 100% scale with background graphics enabled and browser headers and footers disabled. Save the ten-page result as `docs/KnowledgeHub_Client_Overview.pdf`.

This is basic demo authentication, not production identity management: the default passwords and JWT secret are for local training only. Change them in `.env` before sharing the app, keep the API behind HTTPS, and use fictional data only. Customer profile selection remains a demo selector rather than a verified identity.
