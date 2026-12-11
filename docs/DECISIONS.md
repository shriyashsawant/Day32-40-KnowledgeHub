# Design decisions and known limits

This page describes the current application design. Separate teaching examples may demonstrate other patterns; see the [learning guides](guides/README.md).

| Decision | Why | Limit |
|---|---|---|
| Keep the data synthetic and local | Safe, reproducible training and testing | Never use it for real claim decisions or personal data |
| Store customer intake in a separate SQLite database | Accept submissions and register claims without editing bundled seed JSON | Demo identity is not authenticated; local records are shared and synthetic |
| Keep PDFs in Chroma and structured JSON outside the vector index | Exact claim, policy, coverage, and rate values should come from records, not similarity search | PDF wording still requires retrieval and citation checks |
| Use dense + BM25 retrieval with RRF | Combines semantic matches and exact terms | No cross-encoder reranker; retrieval may miss relevant passages |
| Use a LangGraph supervisor/worker chat flow | Makes extracted intent, selected workers, shared results, and handoffs visible | The LLM's intent plan and answer wording are probabilistic |
| Validate the typed plan before any worker runs | Reject malformed fields and unsupported work; add dependencies in Python | Pydantic validation does not establish user identity or claim entitlement |
| Give each LangChain `create_agent` worker one scoped, input-bound tool | Keep tool calls attributable to a business responsibility and constrain inputs | Middleware limits each worker to one tool call; a worker can still fail to call it |
| Fix worker priority in application code | Multi-action requests run in a stable sequence and share prior results | Workers are sequential, not parallel |
| Keep preliminary assessment separate from the chat graph | Assessment has its own pause/resume and reviewer audit lifecycle | The assessment checkpoint is in process memory; pending runs are lost on restart |
| Keep review decisions human-owned | Estimates and rule results are not claim settlements or repair authorizations | Demo reviewer IDs are caller-provided labels, not authenticated identities |
| Use role labels only as training personas | Demonstrate differing UI pages and document retrieval scopes | No authentication or complete server-side RBAC exists; API stays local |

Deterministic here means stable validation, worker ordering, bounded tool calls, and repeatable local calculations/lookups. It does **not** mean the language model always extracts identical intents or writes identical answers.
