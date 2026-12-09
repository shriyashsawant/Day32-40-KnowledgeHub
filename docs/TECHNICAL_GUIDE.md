# KnowledgeHub technical guide

This is a code-aligned explanation of the technologies and choices in Days 32–40. It separates document question answering (RAG) from the Day 40 claims workflow: Day 40 uses deterministic local evidence lookup and rules, not embeddings or an answer LLM.

## Whole project at a glance

```mermaid
flowchart LR
  subgraph RAG[Days 32–34: document Q and A]
    A[PDF / TXT / Markdown] --> B[Loader and metadata]
    B --> C[Recursive splitter]
    C --> D[Gemini embeddings]
    D --> E[(Chroma collections)]
    Q[Question] --> F[Dense vector search]
    Q --> G[BM25 keyword search]
    E --> F
    F --> H[RRF hybrid merge]
    G --> H
    H --> I[Optional cross encoder rerank]
    I --> J[Gemini answer with citations]
    E --> K[Metadata access filters]
  end
  subgraph Workflow[Days 35–40: tools and review workflow]
    U[Task] --> L[Typed state and tools]
    L --> M[LangGraph nodes and routes]
    M --> N[Policy, evidence, estimate]
    N --> O[Preliminary report]
    O --> P[Human review pause]
    P --> R[Decision and SQLite audit]
  end
```

## Day 40 LangGraph: purpose, graph, and decisions

LangGraph passes one typed state between small Python node functions. Here it controls a fixed claims workflow, routes unknown claim IDs to an early end, and pauses before a human decision. It does not generate the coverage result. Policy rules, estimate arithmetic, and report fields come from deterministic code and synthetic data.

LangGraph was selected because this increment needs ordered steps, a visible conditional branch, and a pause that resumes from the same point. A plain Python function is enough for a one-shot calculation, but does not show a checkpointed workflow. An autonomous agent or multi-agent design would add decisions the fixed lesson does not need.

```mermaid
flowchart TD
  S([START]) --> A[load_claim]
  A --> B{claim exists?}
  B -->|no| X([END: failed])
  B -->|yes| C[check_policy]
  C --> D[retrieve_evidence]
  D --> E[calculate_estimate]
  E --> F[prepare_report and create review request]
  F --> G[[await_human_review: interrupt and checkpoint]]
  G -. reviewer sends Command resume .-> H[apply_human_decision]
  H --> I[save SQLite audit event]
  I --> T([END])
```

| Feature | What it does | Why this choice fits |
|---|---|---|
| Typed `AssessmentState` | Names claim, execution, policy, evidence, estimate, report, and review values | Makes data passed between nodes visible to a beginner. |
| `load_claim` and conditional edge | Looks up a synthetic claim, then continues or ends | Unknown IDs stop cleanly without fabricated results. |
| Policy node | Runs the shared Python coverage rules | Deterministic and inspectable; the LLM does not decide coverage. |
| Evidence node | Searches included PDFs with a simple local lexical score | Offline and repeatable; Day 40 does not call Chroma here. |
| Estimate node | Applies the JSON rate card with arithmetic | Same input produces the same indicative estimate. |
| Report node | Joins facts and citations and creates an idempotent review request | Keeps the recommendation preliminary and reviewable. |
| `interrupt()` | Stops graph execution and returns the report for a person | No reviewer decision is applied before the explicit pause. |
| `MemorySaver` | Stores graph checkpoint in process memory by `thread_id` | Very simple for local pause/resume; lost on process restart. |
| `Command(resume=...)` | Resumes the paused thread with the review form values | Continues at the review node without repeating earlier work. |
| SQLite audit | Saves decisions and reasons separately from graph state | Case history persists after restart, unlike `MemorySaver`. |

The graph lives in `src/knowledge_hub/day40_release.py`. The Streamlit caller is `scripts/day40_streamlit_app.py`. The HTTP alternative is `src/knowledge_hub/day40_api.py`.

### Memory: exactly what is implemented

“Memory” here refers to three simple mechanisms with different jobs; none is a long-term user profile or Redis cache.

1. **Day 34 conversation history** (`src/knowledge_hub/conversation.py`): a Python in-memory dictionary keyed by session ID. It keeps a short prior question so a follow-up can be expanded for retrieval. This helps questions like “what about contractors?” retain context. It disappears when the process stops and is not a durable chat transcript.
2. **LangGraph checkpoint** (`MemorySaver`): stores the current Day 40 workflow state between `interrupt()` and `Command(resume=...)`. It enables a human to inspect a preliminary report and decide later. Streamlit keeps the graph in its session state, but both the session and checkpoint are temporary; restarting the server loses pending reviews.
3. **SQLite review ledger** (`src/knowledge_hub/day39_reliability.py`): stores review requests and append-only human decisions, reasons, timestamps, and status. This is durable local audit history, not conversational memory and not the LangGraph checkpoint.

This separation is intentional: conversation context helps retrieval; a graph checkpoint resumes work; an audit database preserves completed human actions. Persistent cross-session chat memory, Redis, and distributed durable graph checkpoints are not implemented.

## Document loading and splitting

`src/knowledge_hub/loaders.py` supports `.pdf`, `.txt`, and `.md`. `PyPDFLoader` makes one document per PDF page so page citations are possible. `TextLoader` reads text and Markdown as UTF-8. The loader adds path/source, file name, and one-based page number, plus safe defaults for source group, document type, access level, and date.

Markdown can include a simple opening `---` key/value block. The project parses this small flat format itself; it is not a full YAML parser. Claims-pack ingestion instead reads `document_metadata.json` and attaches manifest values such as document ID, title, version, department, access level, and effective date to pages. These values are supplied by a path, front matter, loader, or manifest. They are **not guessed by a model**.

The normal splitter is LangChain `RecursiveCharacterTextSplitter`, set to **700 characters with 100 characters of overlap**. It tries paragraph, line, word, then character boundaries. This usually keeps sentences and paragraphs readable while overlap preserves context at chunk edges. It is a straightforward teaching baseline, not a claim of optimal settings. `semantic_chunks()` exists as an experiment but is not the default path. The splitter counts characters, while embedding API limits count tokens, so unusual text should be checked against the model's limit.

## Embeddings and vector database

The configured document/query embedding is `gemini-embedding-001` (`EMBEDDING_MODEL` can override it). It turns text into a numeric vector for semantic comparison. The same model is used to embed source chunks and search queries so their vector spaces match. Google documents a default output of **3,072 dimensions**, selectable smaller output dimensions, and a maximum input length of **2,048 tokens** for this model ([Google embedding guide](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/embeddings/get-text-embeddings)).

The current local `data/chroma` snapshot had:

| Chroma collection | Stored chunk vectors | Values per vector |
|---|---:|---:|
| `knowledgehub_claims` | 31 | 3,072 |
| `knowledgehub` | 5 | 3,072 |
| **Total in this snapshot** | **36** | **3,072 each** |

That is a measurement of the current local files, not a fixed project limit. Re-ingestion replaces a collection. Each final chunk gets one stored vector; query vectors are computed for search and are not added as source records. Chroma stores vectors, chunk text, and metadata in persistent named collections under `data/chroma/`.

Chroma was chosen because it is local, persistent, simple to install for a single-user learning project, and has a direct LangChain wrapper. There is no 36-vector cap in this code. Thirty-six vectors are tiny for Chroma; practical capacity depends on disk, memory, and deployment configuration. A 3,072-value vector costs more storage than a smaller one as the corpus grows. This local setup does not configure distributed operation, production access control, or backup automation.

## Metadata, user identity, scope, and filtering

Chunk metadata describes the **source document**, not the logged-in person. The retrieval allowlist is `source_group`, `document_type`, `effective_date`, `department`, and `access_level`; ingestion attaches these values to each chunk. Chroma stores the attributes alongside each chunk and vector.

`build_metadata_filter()` validates allowed fields and applies exact string equality; multiple conditions are combined with AND. `build_access_filter()` also requires explicit allowed `source_group` values and combines them with relevance filters. The scoped metadata search passes this Chroma filter into similarity search so the database excludes out-of-scope chunks from the candidate results.

**Current limitation:** there is no authenticated user ID in document metadata or in this demo UI. Examples use a fixed role or application-provided group list. This is a metadata-filtering lesson, not a production authorization system. In a real deployment, the server should validate the login, map that verified identity to authorized groups/cases, and pass only that server-derived scope to retrieval. Do not treat a browser-provided `user_id`, select box, or LLM output as proof of access. Identity belongs in the authenticated request/audit context; allowed group/case scope governs document filtering.

```mermaid
flowchart LR
  A[File / manifest] --> B[Explicit document metadata]
  B --> C[Metadata copied to each chunk]
  C --> D[(Chroma text, vector, metadata)]
  U[Verified identity in real deployment] --> V[Server resolves allowed groups]
  V --> F[Access scope filter]
  T[Optional exact topic/date filters] --> G[AND conditions]
  F --> G
  G --> H[Filtered similarity search]
  D --> H
  H --> R[Scoped candidate chunks]
```

## Retrievers, reranking, and answer model

The default answer path in `src/knowledge_hub/rag.py` is **hybrid retrieval**:

1. **Dense search** uses Chroma vector similarity and helps when query and source use different wording.
2. **Sparse search** uses BM25 over simple tokens and helps exact terms, policy numbers, and claim IDs.
3. **Reciprocal Rank Fusion (RRF)** combines rank positions, not incomparable raw scores, and deduplicates the same passage. The implementation uses rank constant 60.
4. **Optional reranking** uses `cross-encoder/ms-marco-MiniLM-L-6-v2` to score each question-passage pair jointly and reorder a larger candidate pool. It runs only with the `--rerank` option because it adds model download, memory, and query time.

Reranking is included for the Day 33 second-stage ranking lesson. It is optional, is not active by default, and is not part of the Day 40 graph. Day 40 evidence search is a local lexical lookup over the synthetic PDFs. Query rewriting and separate query reranking are not implemented.

The RAG answer path uses LangChain `ChatGoogleGenerativeAI` with the configured `CHAT_MODEL` (default `gemini-3.5-flash-lite`), temperature 0, 10-second timeout, and up to two retries. It receives the original question and selected passages labeled by source and page; the prompt requires an evidence-grounded answer and citations, or an explicit “not found” response. A citation fallback preserves source links if generation fails. This LLM is used by Day 33 `answer_question()` and related RAG demos. **Day 40 does not use this chat model.** Its report is assembled by deterministic Python functions.

## Why these technologies and where they are used

| Technology | Code location | Reason selected | Practical limit |
|---|---|---|---|
| Recursive splitter | `chunking.py`, ingest scripts | Natural text boundaries and easy-to-understand overlap | Character size is not token size; tune for another corpus. |
| Gemini embeddings | `vector_store.py` | One managed model for source and query vectors | Requires API access during embedding; 3,072 dimensions consume storage. |
| Chroma | `vector_store.py` | Persistent local vector DB with simple LangChain integration | Local demo settings only; no production security/HA configured. |
| BM25 + dense + RRF | `retrieval.py` | Combines exact terms and semantic similarity without score-scale confusion | BM25 builds a small local index per query in this teaching version. |
| Cross-encoder | `reranking.py` | Directly compares query and passage for second-stage ordering | Optional extra model cost/time; not used by Day 40. |
| Gemini chat model | `rag.py` | Produces readable grounded answers from retrieved context | It can still err; citations and fallback help, but human validation matters. |
| LangGraph | `day40_release.py` | Makes branching and review pause/resume explicit | Day 40 checkpoint uses in-memory storage. |
| SQLite | `day39_reliability.py` | Simple local durable audit ledger without a separate service | Single-machine teaching setup, not a shared production database. |
| Streamlit | `scripts/day40_streamlit_app.py` | UI can be written in basic Python without a frontend build | No login; session state/checkpoint is temporary. |
| FastAPI | `day40_api.py` | Optional typed local HTTP endpoints | No authentication; local synthetic use only. |

## Run

```bash
python3.13 -m pip install --user --break-system-packages -e .
python3.13 -m streamlit run scripts/day40_streamlit_app.py
```

Use `CLM-1004`, inspect the report, and try each reviewer choice. The optional API can be started with `python3.13 -m uvicorn knowledge_hub.day40_api:app --host 127.0.0.1 --port 8000`.

Query rewriting, persistent chat memory, Redis caching, knowledge graph retrieval, and broader MCP use remain advanced topics outside the current increment; the docs identify those boundaries rather than suggesting they are already built.
