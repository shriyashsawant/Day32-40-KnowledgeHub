# Day 40: Release, integrate, and explain

For the full LangGraph diagram, memory explanation, and detailed technology selection rationale, see [TECHNICAL_GUIDE.md](TECHNICAL_GUIDE.md).

This release lesson joins the existing RAG, synthetic claims data, deterministic policy lookup, estimate calculator, review ledger, and human review pause into one traceable demonstration. It is a local learning project, not an insurance decision system.

## Run the release flow

Install from the repository root with `python3.13 -m pip install --user --break-system-packages -e .`. Set `GOOGLE_API_KEY` only for Gemini-backed embedding or answer exercises. The Day 40 flow itself can use local synthetic PDF search.

```bash
# Rebuild the dedicated synthetic claims collection from the included PDFs.
python3.13 -m scripts.ingest_claims_pack

# Run CLM-1004 through policy, evidence, estimate, review pause, and approval.
python3.13 -m scripts.day40_release_demo

# Try a different human branch or an explicit reviewer change.
python3.13 -m scripts.day40_release_demo --decision override --new-recommendation request_more_information --reason "Need close-up photo"

# Compare current deterministic checks against the saved baseline.
python3.13 -m scripts.day40_release_check

# Run the optional local HTTP API.
python3.13 -m uvicorn knowledge_hub.day40_api:app --host 127.0.0.1 --port 8000
```

Run the primary Streamlit UI with `python3.13 -m streamlit run scripts/day40_streamlit_app.py`.

The demonstration is `CLM-1004`. It uses an included synthetic claim, applies fixed coverage rules, retrieves policy/SOP passages with source references, calculates an indicative rate-card estimate, prepares a preliminary report, then pauses. The reviewer supplies an explicit decision; the graph resumes on the same thread and writes the decision to the audit ledger. The estimate is deterministic and is not an offer or payment authorization.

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
| `src/knowledge_hub/day40_release.py` | Typed LangGraph state, deterministic claim/policy/evidence/estimate steps, interrupt and resume |
| `scripts/day40_streamlit_app.py` | Simple Streamlit screen for assessment, reviewer decision, and case history |
| `src/knowledge_hub/day40_api.py` | Optional FastAPI wrapper for search, assessment, review, audit, and health |
| `src/knowledge_hub/day39_reliability.py` | Idempotent review request and durable SQLite decision audit |
| `scripts/ingest_claims_pack.py` | Rebuild only the dedicated synthetic claims Chroma collection |
| `scripts/day40_release_demo.py` | Human-readable pause and resume demonstration |
| `scripts/day40_release_check.py` | Separate retrieval, tool, routing, review, and reliability scorecards |

| Method | Use |
|---|---|
| `GET /health` | Local process health and version |
| `GET /knowledge/search?q=...` | Cited synthetic knowledge search |
| `POST /claims/{claim_id}/preliminary-assessment` | Run assessment and pause for human review |
| `POST /reviews/{review_id}/decision` | Resume the checkpoint with a reviewer decision |
| `GET /cases/{claim_id}/audit` | Read recorded review history |

## Scorecards and baseline

The release checker keeps five independent counts so one passing area cannot hide a failure in another: 20 retrieval questions, 10 tool checks, 8 routing cases, 3 human-review branches, and 5 reliability cases. It saves the initial snapshot in `docs/reports/day40_baseline.json` and subsequent results in `docs/reports/day40_latest.json` with metric deltas.

The retrieval score is a reproducible lexical corpus baseline over the included synthetic pack; it is not a measured Chroma embedding or reranker score. Faithfulness and answer relevance need a model judge and are not claimed by this offline check. Current local baseline: Recall@5 0.8889 and MRR 0.6944; tool 10/10, routing 8/8, review branches 3/3, reliability 5/5. Re-run the script after changing data or code.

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

The project intentionally does not add query rewriting, a separate query reranker, persistent conversational memory, Redis caching, knowledge-graph retrieval, or additional MCP scope as Day 40 requirements. These remain optional advanced topics for a later increment.
