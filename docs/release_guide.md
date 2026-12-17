# Release and operations

For the chat orchestration, conversation history, assessment checkpoint, and detailed technology rationale, see [TECHNICAL_GUIDE.md](TECHNICAL_GUIDE.md).

The current application joins customer claim intake, officer screening, synthetic claims data, policy lookup, estimates, and a reviewer decision. It is a local learning project, not an insurance decision system.

## Run the release flow

Install from the repository root with `python -m pip install -e .`. Set `GOOGLE_API_KEY` for Gemini-backed chat and PDF embedding/index creation.

```bash
# Rebuild the dedicated synthetic claims collection from the included PDFs.
python -m backend.scripts.ingest_claims_pack

# Run the automated tests.
python -m pytest -q

# Start the API and frontend together.
./run.sh
```

Press Ctrl+C in that terminal to stop both. To run services separately or use
port 8000, start Uvicorn and set `KNOWLEDGEHUB_API_URL` for Streamlit.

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
| `backend/src/knowledge_hub/claims/assessment.py` | Typed LangGraph state, deterministic claim/policy/evidence/estimate steps, interrupt and resume |
| `backend/src/knowledge_hub/data/claim_intake.py` | Local SQLite customer submission queue and officer registration |
| `frontend/app.py`, `frontend/ui/` | Streamlit entry point and persona-specific Chat, File a claim, Claims, Claim intake, Review, and History screens |
| `backend/src/knowledge_hub/api/api.py` | FastAPI backend for search, assessment, review, audit, and health |
| `backend/src/knowledge_hub/data/reviews.py` | Idempotent review request and durable SQLite decision audit |
| `backend/scripts/ingest_claims_pack.py` | Rebuild only the dedicated synthetic claims Chroma collection |

| Method | Use |
|---|---|
| `GET /health` | Local process, synthetic-data, and index availability indicators |
| `POST /chat` | Run the Gemini tool loop; return answer/citations |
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
- Assessment pause/resume uses a local SQLite LangGraph checkpointer. For multi-replica production use, configure a shared production-grade checkpointer.

## Limits and extension points

All included records are synthetic. Coverage decisions and estimates are deterministic educational examples. The API has no identity provider, rate limiting, or production authorization. Assessment checkpoints and the review audit are stored in separate tables in the same SQLite file. The offline retrieval score does not evaluate generated answer quality. These limits are explicit so the demo cannot be mistaken for a production claims workflow.

The project intentionally does not add cross-encoder reranking, Redis caching, or knowledge-graph retrieval.
