# Day 39 — Make calls safer and keep a review log

## Goal

Show a few practical reliability habits around bounded calls and review records.

## What was implemented

`day39_reliability.py` provides bounded retry/timeout helpers, idempotent review request creation, reviewer decision validation, and a SQLite audit timeline. It records the previous and next status, reviewer, reason, and any revised recommendation or missing documents. `day39_adk_agent.py` is a small ADK comparison over the same synthetic data.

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

- `day39_reliability.py` contains small reliability helpers and audit persistence.
- `day39_adk_agent.py` and `scripts/day39_adk_demo.py` compare a simple ADK agent.

```bash
python3.13 -m pytest tests/test_day39_reliability.py -q
python3.13 -m scripts.day39_adk_demo
```

The ADK example needs the configured Google key. The reliability tests run offline.

## What to check

Tests verify that repeated requests reuse the same idempotency key, invalid decisions are rejected, and decisions append to the review history.

## Keep in mind

This example uses local SQLite and simple retry rules. It is not a distributed audit service. The ADK comparison is an optional framework example; the main application does not need it.
