# Reliability and review audit

## Goal

Show a few practical reliability habits around bounded calls and review records.

## What was implemented

`src/knowledge_hub/retrieve/reliability.py` provides idempotent review request creation, reviewer decision validation, and a SQLite audit timeline. The former optional ADK comparison was removed.

## Why

Short transient retries help recover from temporary failures. A timeout stops a stalled call. Idempotency prevents an accidental repeat from creating a second request for the same key. An audit timeline keeps human choices separate from the model's preliminary recommendation.

## Flow

```mermaid
flowchart TD
    A[Request] --> R[Retry only transient failure within limit]
    R --> T[Stop at timeout]
    T --> I[Create or reuse review request]
    I --> H[Human decision]
    H --> V[Validate required fields]
    V --> L[Append SQLite audit event]
```

## Main code and run

- `src/knowledge_hub/retrieve/reliability.py` contains review audit persistence.
- `tests/test_reliability.py` covers idempotency and decision validation.

```bash
python -m pytest tests/test_reliability.py -q
```

The reliability tests run offline.

## What to check

Tests verify that repeated requests reuse the same idempotency key, invalid decisions are rejected, and decisions append to the review history.

## Keep in mind

This example uses local SQLite. It is not a distributed audit service.
