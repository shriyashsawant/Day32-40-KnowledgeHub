# Agent team pattern (not used by the app)

## Goal

This page describes a conceptual multi-agent pattern for comparison. KnowledgeHub does not implement an agent team.

The live chat path is one LangGraph agent with bound deterministic tools in `backend/src/knowledge_hub/chat/`; see [Local tool routing](local_tool_routing.md).

## What was implemented

No supervisor or Researcher/Analyst/Writer workers are part of the application. The current agent decides whether to call one or more bound tools, receives their results, and writes a grounded answer.

## Why

In a larger system, named workers can separate responsibilities. They add orchestration complexity, so this starter project intentionally uses one agent and a small tool set instead.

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

- The diagram below is conceptual only; it does not correspond to current source files.
- The live implementation is covered by `tests/test_chat_graph.py`.

```bash
python -m pytest tests/test_chat_graph.py -q
```

## What to check

Compare the conceptual supervisor loop below with the simpler live flow in [Local tool routing](local_tool_routing.md).

## Keep in mind

Do not interpret the diagram below as a description of KnowledgeHub's runtime.
