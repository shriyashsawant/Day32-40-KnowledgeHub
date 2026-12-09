# Day 38 — Share selected tools through MCP

## Goal

Expose a few existing claim and knowledge functions using the Model Context Protocol (MCP), then call them from a separate client process.

## What was implemented

`day38_mcp_tools.py` wraps claim lookup, deterministic coverage lookup, and bounded knowledge search as MCP tools. `scripts/day38_mcp_server.py` starts the server over stdio. `scripts/day38_mcp_client.py` launches it, discovers available tools, and calls them. A small research graph turns a bounded set of tool results into an answer with citations.

## Why

MCP gives a standard way for a client to discover and call tools exposed by another process. Keeping the server separate makes the handoff visible without changing the underlying Python functions.

## Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant M as MCP Server
    participant D as Local synthetic data
    C->>M: Start stdio and discover tools
    C->>M: Call claim / coverage / search
    M->>D: Run existing safe function
    D-->>M: Return bounded result
    M-->>C: Return tool result
    C->>C: Collect citations and summarize
```

## Main code and run

- `day38_mcp_tools.py` defines the MCP-facing tools.
- `day38_mcp_graph.py` runs the bounded evidence-gathering flow.
- `scripts/day38_mcp_server.py` and `scripts/day38_mcp_client.py` demonstrate the separate process.

```bash
python3.13 -m scripts.day38_mcp_client
```

## What to check

The client lists the tool names, calls selected ones, and prints structured results with source references. A missing claim returns a controlled error.

## Keep in mind

This is one local stdio MCP server and a few tools. It does not add Redis, a knowledge graph, persistent memory, query rewriting, or extra reranking. MCP is an advanced extension and can be postponed in a beginner-only walkthrough.
