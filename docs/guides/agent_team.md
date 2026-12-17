# Agent team

## Goal

Use a supervisor to route a request through three deterministic workers and record the handoffs.

The former standalone `agent_team.py` and notebook example were removed in the refactor. The live chat path is a single bound-tool LangGraph agent in `src/knowledge_hub/api/chat.py`; see [Local tool routing](local_tool_routing.md).

## What was implemented

The old deterministic Researcher/Analyst/Writer walkthrough is no longer included. The current chat flow extracts a validated request plan, runs selected deterministic Python tools, and writes a grounded answer.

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

- `src/knowledge_hub/api/chat.py` contains the current chat implementation.
- `tests/test_chat_graph.py` contains focused tests.

```bash
python -m pytest tests/test_chat_graph.py -q
```

## What to check

See how the current graph validates a plan and dispatches approved worker actions.

## Keep in mind

The workers are plain deterministic functions. They do not run separate models, call external systems, or make unsupervised decisions.
