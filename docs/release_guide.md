# Release and operations

For the full LangGraph diagram, memory explanation, and detailed technology selection rationale, see [TECHNICAL_GUIDE.md](TECHNICAL_GUIDE.md).

The current application joins customer claim intake, officer screening, synthetic claims data, policy lookup, estimates, and a reviewer decision. It is a local learning project, not an insurance decision system.

## Run the release flow

Install from the repository root with `python -m pip install -e .`. Set `GOOGLE_API_KEY` for Gemini-backed chat and PDF embedding/index creation.

```bash
# Rebuild the dedicated synthetic claims collection from the included PDFs.
python -m scripts.ingest_claims_pack

# Run the automated tests.
python -m pytest -q

# Run the optional local HTTP API.
python -m uvicorn knowledge_hub.api.api:app --host 127.0.0.1 --port 8001
```

Port 8000 is an alternative when available; set `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000` for the Streamlit process if you choose it.

Run the primary Streamlit UI with `python -m streamlit run scripts/streamlit_app.py`.

Customers submit a request in Streamlit. A claims officer screens its evidence and policy flags, then registers it for assessment or returns it for more information. Registered claims use the existing assessment graph, which prepares an indicative report and pauses for a reviewer decision. The estimate is deterministic and is not an offer or payment authorization.

## End-to-end flow

```mermaid
flowchart TD
    A[Load synthetic claim] --> B[Check policy and coverage]
    B --> C[Retrieve policy and SOP evidence]
    C --> D[Calculate indicative estimate]
    D --> E[Prepare preliminary report and citations]
    E --> F[Create idempotent review request]
    F --> G[Pause for human reviewer]
    G --> H{Reviewer decision}
    H -->|approve| I[Record approval]
    H -->|override with new recommendation| I
    H -->|request more information| I
    I --> J[Resume graph and append audit event]
    J --> K[Return report, status, and audit trail]
```

## Components and API

| Component | Responsibility |
|---|---|
| `src/knowledge_hub/claims/assessment.py` | Typed LangGraph state, deterministic claim/policy/evidence/estimate steps, interrupt and resume |
| `src/knowledge_hub/data/claim_intake.py` | Local SQLite customer submission queue and officer registration |
| `scripts/streamlit_app.py` | Persona-specific Chat, File a claim, Claims, Claim intake, Review, and History screens |
| `src/knowledge_hub/api/api.py` | Optional FastAPI wrapper for search, assessment, review, audit, and health |
| `src/knowledge_hub/retrieve/reliability.py` | Idempotent review request and durable SQLite decision audit |
| `scripts/ingest_claims_pack.py` | Rebuild only the dedicated synthetic claims Chroma collection |

| Method | Use |
|---|---|
| `GET /health` | Local process, synthetic-data, and index availability indicators |
| `POST /chat` | Route a chat turn through LangGraph and return answer/citations |
| `POST /knowledge/search` | Cited synthetic knowledge search |
| `POST /claims/{claim_id}/preliminary-assessment` | Run assessment and pause for human review |
| `POST /reviews/{review_id}/decision` | Resume the checkpoint with a reviewer decision |
| `GET /cases/{claim_id}/audit` | Read recorded review history |

## Verification

Run `python -m pytest -q` for the current automated checks. The suite covers retrieval, claims intake, assessment/review, and the Streamlit/API contracts; it does not provide a production release scorecard.

## Local operations checklist

- Keep API keys in environment variables or a deployment secret store; never commit `.env`.
- Use structured progress events with claim and execution correlation IDs; do not log full claim evidence or secrets.
- Validate request sizes, claim IDs, reviewer decisions, and required override/missing-information fields.
- Require an authenticated role and case-level authorization before exposing this API beyond localhost. The teaching API currently has no authentication.
- Use safe error responses; retain diagnostic detail only in protected server logs.
- Keep the health route cheap and free of model calls.
- Protect and back up the SQLite audit file and Chroma index. Rebuild the synthetic Chroma collection from the included source PDFs if needed.
- Use only the cleaned synthetic pack; define retention and deletion rules before using real personal or claims data.
- Review Docker base image and dependencies, add non-root runtime and deployment secrets, and configure an external persistent volume before production use.
- The workflow checkpoint for pause/resume is currently in memory. Use a durable LangGraph checkpointer and shared store before process restarts or multiple replicas.

## Limits and extension points

All included records are synthetic. Coverage decisions and estimates are deterministic educational examples. The API runs with a local claims-officer role and no identity provider, rate limiting, or production authorization. The graph uses an in-memory checkpoint; the review audit is stored separately in SQLite. The offline retrieval score does not evaluate generated answer quality. These limits are explicit so the demo cannot be mistaken for a production claims workflow.

The project intentionally does not add query rewriting, cross-encoder reranking, persistent conversational memory, Redis caching, or knowledge-graph retrieval.
