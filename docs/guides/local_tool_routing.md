# Local tool routing

This repository does not use MCP. Tools are ordinary typed Python functions executed by the FastAPI-hosted LangGraph application.

The chat graph has a planner agent followed by five specialist agents (claim, rate-card, policy, coverage, and document retrieval) and a writer agent. The planner extracts one typed request; fixed LangGraph edges run specialists in order, and unselected specialists pass through. There is no ReAct loop. PDF evidence comes from Chroma; claim, policy, coverage, and rate-card data come directly from JSON. Common damage labels with spaces or hyphens are normalized to JSON labels such as `fire_damage`.

Run PDF ingestion and the local services as shown in the project README. The browser posts to FastAPI; it does not invoke the model or retrieve documents directly.
