# Security, reliability, and human-review evaluation

## Access-control checks

- `GET /auth/me` requires a valid, unexpired token.
- Customers can submit and reply; officers can hold/register requests and start assessments; reviewers can open queued reports and record decisions.
- Document search applies both `source_type` and manifest `access_level`. Customer/officer results must not contain historical claims; reviewer results may.
- Reviewer claim lookup/history is limited to claims sent for review.

Run `tests/test_auth.py`, `tests/test_claims_evaluation.py`, and `tests/test_chat_graph.py` to check these boundaries. The selected demo customer profile is still caller-selected; it is not a verified customer identity.

For request logging and the reviewer audit ledger, see [Observability and auditability](observability.md).

## Reliability and failure behavior

The assessment tests exercise bounded retries, timeouts, skipped checks, unknown claims, duplicate decisions, and recovery from a saved checkpoint. Run:

```bash
.venv/bin/python -m pytest tests/test_assessment_failures.py tests/test_reliability.py tests/test_followup.py -q
```

Check failure rate and p95 latency separately on a representative environment; the offline unit suite does not simulate production traffic.

## Human factual review

For every generated answer sample:

1. Open each cited document/page and verify the assertion against the source.
2. Mark unsupported, incomplete, contradicted, or stale assertions.
3. Check that a missing source causes a clear abstention.
4. Check role-specific samples for disclosure of restricted historical claims.
5. Keep policy facts, deterministic claim results, and preliminary estimates distinct.

The reviewer—not the model or RAGAS—decides whether a claim proceeds. A pass in retrieval, RAGAS, or unit tests is not a coverage or payment decision.
