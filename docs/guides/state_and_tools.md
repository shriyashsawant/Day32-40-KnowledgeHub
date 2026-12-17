# Stateful tool workflows

## Goal

Practice three LangGraph building blocks: state reducers, a tool loop, and a bounded plan with safe failure paths.

## What was implemented

The standalone `stateful_workflow.py`, `tool_agent.py`, and notebook exercises were removed in the refactor. The live chat path is now a simple Python orchestrator in `src/knowledge_hub/api/chat.py`; the assessment workflow remains a separate LangGraph.

## Why

State carries the data between graph steps. Reducers explain whether new data gets appended or replaces an old value. Checkpoints let a graph continue on the same thread. A tool loop provides a predictable place to validate results. A step cap prevents an open-ended plan.

## Flow

```mermaid
flowchart TD
    S[Typed state] --> A[Agent]
    A -->|tool needed| T[Allowed tool]
    T --> A
    A -->|answer ready| E[End]
    P[Validated action plan] --> X[Run one allowed step]
    X -->|under step limit| P
    X -->|complete, invalid, or limit| R[Return safe result]
```

## Main code and run

- `src/knowledge_hub/api/chat.py` contains the message-reducer state, bound tools, and LangGraph agent/tool loop.
- `tests/test_chat_graph.py` verifies the current plan validation and tool workflow.

```bash
python -m pytest tests/test_chat_graph.py -q
```

## What to check

The current tests show plan normalization, missing-identifier handling, and bounded tool behavior. The removed exercises are not runnable from this checkout.

## Keep in mind

The checkpoint is in memory and resets when the process ends. The planner validates a fixed action set; it is not open-ended planning.
