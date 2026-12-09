# Decisions and known limits

| Decision | Reason | Limit |
|---|---|---|
| Use global Python 3.13 per the user's setup preference | The user explicitly requested global dependencies only | `environment.yml` is kept as an optional course recipe, but this installation uses global user site-packages |
| Use `Document` objects and LangChain loaders | This follows the assignment and preserves source metadata | PDF scans need OCR, which is not included |
| Use RecursiveCharacterTextSplitter as the default | It is simple, predictable, and configurable | Character count does not exactly equal token count |
| Include a small semantic-boundary experiment | The assignment asks for a configured-embedding experiment | Adjacent sentence similarity is only a teaching heuristic |
| Use Gemini embeddings for chunks and query | The assignment names Gemini and compatible vectors matter | API access, quotas, and model availability are external requirements |
| Use a persistent local Chroma collection | It demonstrates reopening after process exit | A single local directory is not a multi-user production database |
| Create this as a new standalone folder | The requested `insurance_llm` repository was not present in the local workspace | Copy the package into that existing repository when it is available; do not rename its folder |
| Replace the named collection on each ingest | Keeps sample reruns straightforward and deterministic | Do not use this behavior when multiple batches must accumulate |
| Keep advanced features tightly bounded to portal requirements | Day 34 asks for session-scoped context and a small graph proof; Day 35 asks for tool calling | No persistent memory, MCP, Redis, or production GraphRAG service is included |

## Day 34

- Parse only flat Markdown front matter so the metadata example stays understandable without a YAML dependency.
- Use exact-match AND filters for source group and document type, then add an application-controlled allowed-group clause. Relevance filters are not authorization; production code must build the scope from a verified user identity.
- Keep short conversational turns in a process-local map keyed by session ID. This demonstrates context resolution and session isolation without persistent memory infrastructure.
- Use a short hand-checked triple list with source text and file provenance rather than an LLM extraction pipeline or graph database. This makes graph traversal reproducible and exposes the proof-of-concept limits.

## Day 35

- Register business functions through Pydantic schemas and execute them only through an application-side allowlist. Model output never runs as code.
- Keep the Gemini tool loop bounded and trace the model request, Python execution, and returned result separately.
- Use LangGraph for one deterministic typed-state workflow with conditional routing; keep it separate from the model-selected tool loop so the two execution styles are easy to compare.
- Use synthetic claims data and retain a human-review note; the sample rule is not a real coverage decision.

