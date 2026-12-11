# Local tool routing

This repository does not use MCP. Tools are ordinary typed Python functions executed by the FastAPI-hosted LangGraph application.

The chat graph has no keyword-based task router. Gemini receives the full request and five typed tools—claim lookup, rate-card estimate, policy lookup, coverage check, and document retrieval—and chooses which to call. A fixed executor validates tool names and returns deterministic tool results to the model. PDF evidence comes from Chroma; claim, policy, coverage, and rate-card data come directly from JSON.

Run PDF ingestion and the local services as shown in the project README. The browser posts to FastAPI; it does not invoke the model or retrieve documents directly.
