# Observability and auditability

## What is logged now

Each FastAPI request produces one basic log record with:

- a generated request ID,
- HTTP method and route template,
- status code, and
- elapsed milliseconds.

The API returns that ID in the `X-Request-ID` response header. Streamlit shows the last received ID under **Session details**, so it can be matched to the API terminal log. Search/chat prompts, request bodies, bearer tokens, and customer IDs are not written to this request log.

## What is retained for audit

- Chat messages and their source citations are stored in SQLite under the chat session.
- Assessment progress is saved in LangGraph’s SQLite checkpoint tables.
- Review requests, reviewer identity, decision, reason, and time are saved in the review ledger.
- Claim-intake state changes and customer replies are saved as claim timeline events.

Use the review **History** page and `/cases/{claim_id}/audit` to inspect the decision record. A request log tells when and how long an API call took; it does not replace the detailed review ledger.

## Current limits

Logs are local process output. There is no centralized log store, distributed tracing, alerting, or persisted latency dashboard. Token counts and model/provider costs are not captured yet; see the [FinOps guide](finops.md). Keep logs local and synthetic in this training app.

## Basic check

Run `tests/test_api_observability.py` to verify that `/health` returns a request ID and emits a route/status/timing log record. To debug a UI request, copy the ID from Session details and find that ID in the API terminal output.
