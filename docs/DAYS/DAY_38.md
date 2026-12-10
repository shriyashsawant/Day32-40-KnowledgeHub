# Day 38 — Local tool routing in LangGraph

This repository does not use MCP. Tools are ordinary typed Python functions executed by the FastAPI-hosted LangGraph application.

The chat graph starts at a deterministic route node, binds only the tools allowed for that route to Gemini, and uses conditional edges to execute model tool calls or return a direct response. `knowledge_search` retrieves cited policy/SOP/history PDF chunks from Chroma. Claim records, policy records, coverage rules, and repair-rate data remain JSON source-of-truth data and are read by deterministic tools.

Run PDF ingestion and the local services as shown in the project README. The browser posts to FastAPI; it does not invoke the model or retrieve documents directly.
