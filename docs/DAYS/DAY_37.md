# Day 37 — Coordinate three small workers

## Goal

Use a supervisor to route a request through three deterministic workers and record the handoffs.

## What was implemented

`day37_team.py` defines a Researcher, Analyst, Writer, and a supervisor. The supervisor checks the shared state and chooses the next worker. Each worker writes a small result and a trace entry. The examples stream updates, skip research when facts are already present, and intentionally trigger a recursion guard.

## Why

Named workers make responsibilities clear. Shared typed state shows how a result passes between them. A trace makes the order visible. A recursion limit is a simple safety brake if the supervisor routes in circles.

## Flow

```mermaid
flowchart LR
    Q[Question] --> S[Supervisor]
    S --> R[Researcher]
    R --> S
    S --> A[Analyst]
    A --> S
    S --> W[Writer]
    W --> S
    S --> F[Final response]
```

## Main code and run

- `day37_team.py` contains the state, workers, supervisor, and trace.
- `notebooks/day37_s01.ipynb` is the walkthrough.

```bash
python3.13 -m pytest tests/test_day37_team.py -q
```

## What to check

See that worker updates are returned in order, preloaded research facts skip the Researcher, and the deliberate loop ends with the recursion error instead of running forever.

## Keep in mind

The workers are plain deterministic functions. They do not run separate models, call external systems, or make unsupervised decisions.
