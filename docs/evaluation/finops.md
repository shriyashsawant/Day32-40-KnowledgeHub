# FinOps evaluation

## Current measurement status

The API now logs per-request route, outcome, request ID, and elapsed milliseconds. The application does not currently persist per-turn provider token usage, embedding usage, or a price estimate. Do not report a cost-per-answer number from the present logs. The RAGAS run also makes additional Gemini judge and embedding calls, so its cost should be counted separately from answer generation.

Save a reproducible check of usage-field coverage:

```bash
.venv/bin/python -m backend.scripts.evaluate_finops
```

It writes [`finops_latest.json`](../../data/evaluation/finops_latest.json). This reports whether usage/cost fields are present; it does not guess a dollar amount.

## Metrics to collect

For each run and role, record:

- LLM request count, prompt/input tokens, and completion/output tokens.
- Embedding request count and input tokens for indexing and query-time search.
- End-to-end latency and per-stage latency (retrieval, generation, reviewer workflow).
- Retry count, timeout count, and failure rate.
- Chroma index size and SQLite growth for a fixed test corpus.
- Estimated provider cost using a dated pricing snapshot.

Calculate estimated model cost as:

```text
input tokens / 1,000,000 × input price per million
+ output tokens / 1,000,000 × output price per million
+ embedding tokens / 1,000,000 × embedding price per million
```

Keep the model ID, region, pricing source/date, and any cached-token treatment next to each estimate. Pricing changes; an estimate without that metadata is not reproducible.

## Suggested run comparison

Compare a fixed set of chat questions and RAGAS evaluations across prompt or retrieval changes. Report both quality and spend: faithfulness/factual correctness, input/output tokens, model calls, and median/p95 latency. Do not optimize only for token count if accuracy or restricted-data behavior regresses.

The next implementation step for actual FinOps reporting is to persist provider usage metadata at the FastAPI boundary and add an aggregation command. No such telemetry is wired yet.
