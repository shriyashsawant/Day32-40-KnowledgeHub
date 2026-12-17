# Chat state and tools

## Goal

See how the live chat uses LangGraph message state, bound tools, and a short agent/tool loop.

## What was implemented

Chat uses `MessagesState`, whose message reducer appends model and tool messages. `build_chat_graph()` connects one agent node to a `ToolNode`; `tools_condition` routes tool calls back to the agent and ends when the model returns a final reply. There is no separate intent planner, worker team, or chat checkpointer. The assessment workflow is a separate LangGraph and persists checkpoints in the shared SQLite database.

## Why

The message reducer keeps the current turn and tool results together. Typed tools expose the available Python operations; Python enforces record access and performs deterministic lookups/calculations. The graph recursion limit bounds repeated tool calls. Full user/assistant conversation history is stored by the API in SQLite and loaded for the next turn.

## Flow

```mermaid
flowchart TD
    Q[Question + stored history] --> A[Gemini bound to tools]
    A -->|tool call| T[LangGraph ToolNode]
    T -->|ToolMessage appended| A
    A -->|final reply| E[End]
```

## Main code and run

- `backend/src/knowledge_hub/chat/graph.py` defines the `MessagesState` agent/tool loop.
- `backend/src/knowledge_hub/chat/tools.py` defines bound deterministic functions.
- `backend/src/knowledge_hub/chat/chat.py` loads history, invokes the graph, and stores the turn.
- `tests/test_chat_graph.py` covers tool calling and grounded answers.

```bash
python -m pytest tests/test_chat_graph.py -q
```

## What to check

The tests show a no-tool conversational turn and tool-assisted lookup. Run `python -m pytest tests/test_chat_graph.py -q`.

## Keep in mind

Chat history survives process restarts in SQLite. Assessment checkpoints also persist in SQLite; chat itself is not checkpointed as a long-running graph.
