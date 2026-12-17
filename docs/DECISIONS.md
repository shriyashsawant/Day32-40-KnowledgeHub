# Design decisions and known limits

This page describes the current application design. Separate teaching examples may demonstrate other patterns; see the [learning guides](guides/README.md).

| Decision | Why | Limit |
|---|---|---|
| Keep the data synthetic and local | Safe, reproducible training and testing | Never use it for real claim decisions or personal data |
| Store customer intake in a separate SQLite database | Accept submissions and register claims without editing bundled seed JSON | Demo identity is not authenticated; local records are shared and synthetic |
| Keep PDFs in Chroma and structured JSON outside the vector index | Exact claim, policy, coverage, and rate values should come from records, not similarity search | PDF wording still requires retrieval and citation checks |
| Use dense + BM25 retrieval with RRF | Combines semantic matches and exact terms | No cross-encoder reranker; retrieval may miss relevant passages |
| Use one LangGraph tool-calling agent for chat | Keeps message state, typed tool calls, and handoff to deterministic Python tools explicit | Tool selection and answer wording are probabilistic |
| Keep tools typed, deterministic, and small (RAG, claim/policy lookup, coverage, estimate) | Keeps record access and calculations in application code | Tool inputs still require validation and authorization |
| Route general coverage questions to policy-document retrieval | Explain general policy terms without requiring a claim ID or exposing another claim's record | Exact coverage still depends on the user's policy, incident date, exclusions, and review |
| Use a deterministic claim-coverage check only with an identified claim | Keep claim-specific calculations tied to the intended claim record | Sample rules are training examples, not final insurance decisions |
| Keep preliminary assessment separate from chat | Assessment has its own pause/resume and reviewer audit lifecycle | Local SQLite is not a shared production checkpoint service |
| Store chat history and summaries in SQLite | Retain the full transcript while sending a bounded recent context to the model | After 20 messages Python retains recent IDs only, so older free-form details may be lost from model context |
| Keep review decisions human-owned | Estimates and rule results are not claim settlements or repair authorizations | Demo reviewer IDs are caller-provided labels, not authenticated identities |
| Use role labels only as training personas | Demonstrate differing UI pages and document retrieval scopes | No authentication or complete server-side RBAC exists; API stays local |

Deterministic here means stable validation, tool execution, and repeatable local calculations/lookups. It does **not** mean the language model always chooses identical tools or writes identical answers.
