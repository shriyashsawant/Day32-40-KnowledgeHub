# KnowledgeHub

A small document-search and synthetic claims-review application. Customers can file fictional claim requests, Claims Officers can review intake and register claims for assessment, and Claims Reviewers can make a recorded review decision. All data is fictional and intended for training.

## Start with one claim

Open the [nine-page SME overview](docs/KnowledgeHub_Client_Overview.pdf) for the business case, system architecture and role workflows. On page 3, open GitDiagram or GitHub. Open the [local GitDiagram export](docs/architecture.html) in a browser. Use **Jump to group** to focus on one workflow. Click a node to open GitHub or select **Local files**. Use the [five-minute walkthrough](docs/SME_WALKTHROUGH.md) to run the demo. From the repository root with Python 3.11 or newer, run the offline example without a model key or index.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
export PYTHONPATH="$PWD/backend/src${PYTHONPATH:+:$PYTHONPATH}"
.venv/bin/python -m backend.scripts.explain_claim CLM-1001
```

## Run locally

Set `GOOGLE_API_KEY` in your environment or local `.env` for chat. Build the PDF index once for document search.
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

Without a key, use the offline demo, file a claim or review it with keyword evidence. Chat requires a key. See [how tool selection works](docs/ARCHITECTURE.md#6-chat-agent-context-and-tools).

## Verification

Run the [20-question claims benchmark](docs/evaluation.md) offline and the regression suite.

```bash
python -m backend.scripts.evaluate_claims
python -m pytest -q
```

## Where to find the two graphs

Open **Overview** to see claims by status and damage type. The customer dashboard uses the selected customer ID. Officers see the full intake and claim list. Reviewers see only claims awaiting a decision in Overview and Review. History and reviewer chat lookups are limited to claims sent for review.

| Follow this flow | Start here | Continue here |
|---|---|---|
| Chat with Gemini | [Chat agent](backend/src/knowledge_hub/chat/chat_agent.py) | [Chat graph](backend/src/knowledge_hub/chat/chat_graph.py) loops between Gemini and [tools](backend/src/knowledge_hub/chat/chat_tools.py) |
| Answer from documents | [Claims RAG](backend/src/knowledge_hub/retrieve/claim_document_search.py) | [Hybrid search](backend/src/knowledge_hub/retrieve/vector_and_keyword_search.py) combines Chroma and BM25. The chat agent uses the cited passages to answer. |
| Prepare an assessment | [Assessment graph](backend/src/knowledge_hub/claims/assessment_graph.py) | [Supervisor](backend/src/knowledge_hub/claims/assessment_supervisor.py) routes and retries [three rule-based specialists](backend/src/knowledge_hub/claims/assessment_agents.py) |
| Review the decision | [Report and review nodes](backend/src/knowledge_hub/claims/assessment_nodes.py) | [Reviewer screen](frontend/ui/review_queue.py) and [decision ledger](backend/src/knowledge_hub/data/review_records.py) |

### How document search works

Start in [chat_tools.py](backend/src/knowledge_hub/chat/chat_tools.py) at `search_policy_documents()`. Follow these files in [retrieve/](backend/src/knowledge_hub/retrieve).

| File | What it does |
|---|---|
| `claim_document_search.py` | Searches the claims collection and returns text with document IDs and page numbers. |
| `document_filters.py` | Limits the search to documents the user's role can read. |
| `vector_and_keyword_search.py` | Combines Chroma meaning matches and BM25 keyword matches using reciprocal rank fusion. |
| `offline_pdf_search.py` | Reads the exact policy PDF for a known claim and searches local procedures during assessment. |
| `standalone_vector_search.py` | Finds similar passages for the standalone search command. |
| `standalone_document_qa.py` | Builds an answer from retrieved passages for the standalone question command and evaluation. |
| `retries_and_fallbacks.py` | Handles temporary failures and prepares a reply with citations when an answer fails. |

## Project layout

- `backend/src/knowledge_hub/` — API, chat, retrieval, persistence, and claims workflow
- `backend/scripts/` — ingestion, evaluation, and offline demo commands
- `frontend/` — Streamlit entry point and page modules
- `tests/` — regression suite
- `data/` — fictional structured claims data and local indexes
- `docs/` — SME presentation, demo notes, [architecture and code map](docs/ARCHITECTURE.md), and [evaluation](docs/evaluation.md)

To update the presentation, edit [client_overview.html](docs/client_overview.html) and print it to PDF in Chrome at 100% scale with background graphics enabled and browser headers and footers disabled.

This is basic demo authentication, not production identity management: the default passwords and JWT secret are for local training only. Change them in `.env` before sharing the app, keep the API behind HTTPS, and use fictional data only. Customer profile selection remains a demo selector rather than a verified identity.
