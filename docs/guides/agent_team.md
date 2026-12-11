# Agent team

## Goal

Use a supervisor to route a request through three deterministic workers and record the handoffs.

This is a separate deterministic teaching example (`agent_team.py`), not the live chat supervisor. The live chat uses LangChain `create_agent` workers as described in [Local supervisor/worker chat routing](local_tool_routing.md).

## What was implemented

`agent_team.py` defines a Researcher, Analyst, Writer, and a supervisor. The supervisor checks the shared state and chooses the next worker. Each worker writes a small result and a trace entry. The examples stream updates, skip research when facts are already present, and intentionally trigger a recursion guard.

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

- `agent_team.py` contains the state, workers, supervisor, and trace.
- `notebooks/agent_team.ipynb` is the walkthrough.

```bash
python -m pytest tests/test_agent_team.py -q
```

## What to check

See that worker updates are returned in order, preloaded research facts skip the Researcher, and the deliberate loop ends with the recursion error instead of running forever.

## Keep in mind

The workers are plain deterministic functions. They do not run separate models, call external systems, or make unsupervised decisions.
