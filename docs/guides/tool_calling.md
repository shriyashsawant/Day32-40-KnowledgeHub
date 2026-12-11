# Tool calling

## Goal

Expose a small set of named Python functions to the model, validate requests, and show how a simple workflow moves between steps.

## What was implemented

The earlier standalone `business_tools.py`, `agent.py`, and `workflow.py` lesson files were removed in the refactor. The active bounded chat/tool workflow now lives in `src/knowledge_hub/api/chat_graph.py`.

This is an earlier focused tool-calling lesson, not the live chat implementation. The current application flow is documented in [Local supervisor/worker chat routing](local_tool_routing.md).

## Why

A model is good at understanding what a person asks for, but application code should perform exact actions and validate inputs. A small allowlist makes the handoff visible and keeps the lesson understandable. A step limit prevents an accidental endless tool cycle.

## Flow

```mermaid
flowchart LR
    Q[User question] --> M[Model chooses from allowed tools]
    M --> V[Validate tool name and arguments]
    V --> T[Run Python function]
    T --> M
    M --> A[Return final answer]
```

## Main code and run

- `src/knowledge_hub/api/chat_graph.py` contains the active plan validation and worker dispatch.
- `tests/test_chat_graph.py` covers plan normalization and chat behavior.

```bash
python -m pytest tests/test_chat_graph.py -q
```

Live chat needs the configured Google model key. The focused tests use fixed model replies.

## What to check

The output shows which safe tool was called and what result it returned. Try a question that needs no tool and one that needs a lookup.

## Keep in mind

This is a teaching example, not a fully autonomous agent. Only registered functions are callable, and code should validate every argument even if the model supplied it.
