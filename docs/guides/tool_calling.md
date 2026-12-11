# Tool calling

## Goal

Expose a small set of named Python functions to the model, validate requests, and show how a simple workflow moves between steps.

## What was implemented

`business_tools.py` defines typed examples for search, policy lookup, coverage checks, and arithmetic. `agent.py` asks Gemini whether a registered tool is needed, validates the arguments, calls only the functions supplied by the application, and limits the loop. `workflow.py` defines typed state, named nodes, and a conditional path in LangGraph.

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

- `business_tools.py` contains the callable functions and input schemas.
- `agent.py` manages the limited model/tool loop.
- `workflow.py` shows graph nodes and conditional edges.
- `scripts/tools_demo.py` runs the live Gemini example.

```bash
python -m scripts.tools_demo --question "What does the policy say about support roles?"
```

This demo needs the Google model key. Offline tests use fixed model replies.

## What to check

The output shows which safe tool was called and what result it returned. Try a question that needs no tool and one that needs a lookup.

## Keep in mind

This is a teaching example, not a fully autonomous agent. Only registered functions are callable, and code should validate every argument even if the model supplied it.
