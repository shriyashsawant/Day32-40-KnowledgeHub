# Local tool routing

This repository does not use MCP. Tools are ordinary typed Python functions called by bounded LangChain worker agents inside the FastAPI-hosted LangGraph application.

The chat graph uses a supervisor and five workers (claim, rate-card, policy, coverage, and document retrieval), followed by a writer. The supervisor extracts one typed plan, Python validates it and establishes the worker queue, then LangGraph hands control to selected workers in fixed priority order. Each worker is a LangChain `create_agent` with one scoped tool; LangChain handles the tool-call cycle and middleware limits it to one call. The supervisor resumes after each worker and stops when the queue is empty. This is bounded supervisor/worker orchestration, not an open-ended ReAct graph. PDF evidence comes from Chroma; claim, policy, coverage, and rate-card data come directly from JSON. Common damage labels with spaces or hyphens are normalized to JSON labels such as `fire_damage`.

Run PDF ingestion and the local services as shown in the project README. The browser posts to FastAPI; it does not invoke the model or retrieve documents directly.
