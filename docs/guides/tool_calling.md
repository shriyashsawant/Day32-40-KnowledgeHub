# Tool calling

## Goal

Expose a small set of typed Python functions to Gemini and let LangGraph run requested tools.

## What was implemented

The live chat tool flow is implemented in `backend/src/knowledge_hub/chat/`.

## Why

The model interprets the question and chooses among tools bound by the application. `ToolNode` executes only those registered functions. Python functions perform deterministic work and enforce customer scope; the graph recursion limit bounds the loop.

## Flow

```mermaid
flowchart LR
    Q[Question + history] --> M[Gemini bound with tools]
    M -->|tool call| T[LangGraph ToolNode]
    T -->|ToolMessage| M
    M -->|final reply| A[Return answer and sources]
```

## Main code and run

- `backend/src/knowledge_hub/chat/graph.py` defines the agent/tool graph.
- `backend/src/knowledge_hub/chat/tools.py` defines available operations.
- `backend/src/knowledge_hub/chat/chat.py` prepares messages and processes the result.
- `tests/test_chat_graph.py` covers tool selection and chat behavior.

```bash
python -m pytest tests/test_chat_graph.py -q
```

Live chat needs the configured Google model key. The focused tests use fixed model replies.

## What to check

Try a greeting that needs no tool, a general policy question that needs document search, and a claim question that needs structured lookup.

## Keep in mind

This is one small tool-calling agent, not a team of agents. The model cannot access arbitrary Python or files; it can call only the tools supplied to it.
