# Day 36 — State, tools, and a limited plan

## Goal

Practice three LangGraph building blocks: state reducers, a tool loop, and a bounded plan with safe failure paths.

## What was implemented

`day36_stateful.py` demonstrates typed state, reducers that add messages/tags, fields that replace old values, route selection, and a thread-scoped in-memory checkpoint. `day36_agent.py` connects an agent node to a ToolNode and tests no-tool, one-tool, multi-step, unknown-claim, and maximum-step cases. The planner checks each action against a small allowlist and stops after a fixed number of steps.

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

- `day36_stateful.py` contains state and checkpoint exercises.
- `day36_agent.py` contains tool dispatch and bounded planning.
- `notebooks/day36_s01.ipynb` presents the assigned exercises in order.

```bash
python3.13 -m pytest tests/test_day36_stateful.py tests/test_day36_agent.py -q
```

## What to check

The tests show append vs replacement behavior, checkpoint isolation by thread, the tool loop completing, and the planner stopping safely when input is unknown or the limit is reached.

## Keep in mind

The checkpoint is in memory and resets when the process ends. The planner validates a fixed action set; it is not open-ended planning.
