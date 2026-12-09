# Architecture and data flow

## Components

| Component | Job | Input | Output |
|---|---|---|---|
| `loaders.py` | Read PDF, TXT, and Markdown files | A file or folder path | Original text in `Document` objects plus provenance |
| `chunking.py` | Compare recursive and simple semantic boundaries | Documents and chunk settings | Smaller documents with copied provenance |
| `vector_store.py` | Use Gemini vectors and persistent Chroma | Final chunks or a query | Local collection and similarity results |
| `service.py` | Join the loading, splitting, and persistence steps | Folder or search question | Ingestion report or source-aware results |
| `retrieval.py` | Compare vector retrieval with BM25 and combine ranks using RRF | Original question and persisted chunks | Dense, sparse, or hybrid ranked passages |
| `reranking.py` | Score a short candidate list with a cross-encoder | Original question and candidate passages | Reranked passages with visible scores |
| `rag.py` | Compose retrieval context and original question into a grounded answer chain | Question and retrieved passages | Answer, citations, and debug passages |
| `evaluation.py` | Compare retrieval quality and latency over labeled examples | Golden question set | Recall@K, MRR, MAP, and timing |
| `answer_judge.py` | Optionally score answer faithfulness and relevance | Question, evidence, and generated answer | Two model-judged scores with a short note |
| `metadata.py` | Combine relevance filters and an app-supplied allowed-group gate | Query, exact metadata filters, authorized groups | Filtered passages with source metadata |
| `conversation.py` | Keep short turn lists separated by session ID | Session ID and original follow-up | Contextual retrieval query plus grounded answer |
| `graph.py` | Traverse a tiny source-backed relation list | Entity or relationship question | Neighbor edges, shortest path, or a cited graph answer |
| `business_tools.py` | Define typed, validated search and business functions | Model-proposed structured arguments | Python result or validation error |
| `agent.py` | Execute only registered tools with a bounded Gemini loop | User question and tool registry | Answer plus model/app/tool trace |
| `workflow.py` | Run a typed, deterministic LangGraph | Question and optional claim fields | Final state plus conditional-routing trace |
| `day36_stateful.py` | Demonstrate ticket routing, reducers, and per-thread checkpoints | Customer messages and thread IDs | Handler response, accumulated tags/messages, checkpoint history |
| `day37_team.py` | Coordinate deterministic Researcher, Analyst, and Writer workers | Request plus optional preloaded facts | Report, append-only handoff log, or bounded recursion error |
| `scripts/` | Provide easy terminal commands | Command-line arguments | Printed report or search results |

## Ingestion sequence

```mermaid
sequenceDiagram
    actor Learner
    participant CLI as scripts/ingest.py
    participant Service as service.py
    participant Loader as loaders.py
    participant Splitter as chunking.py
    participant Gemini as Gemini embeddings
    participant Chroma as Persistent Chroma
    Learner->>CLI: --path sample_docs
    CLI->>Service: ingest_folder(path)
    Service->>Loader: load_folder(path)
    Loader-->>Service: Documents + failures
    Service->>Splitter: split documents
    Splitter-->>Service: final chunks with metadata
    Service->>Gemini: embed chunks
    Gemini-->>Service: one vector per chunk
    Service->>Chroma: save text, metadata, vectors
    Service->>Chroma: reopen and verification search
    Service-->>Learner: compact ingestion report
```

## Retrieval sequence

```mermaid
sequenceDiagram
    actor Learner
    participant CLI as scripts/search.py
    participant Service as service.py
    participant Gemini as Gemini embeddings
    participant Chroma as Persistent Chroma
    Learner->>CLI: --query "return window"
    CLI->>Service: search_collection(query, limit)
    Service->>Gemini: embed query with same model
    Gemini-->>Service: query vector
    Service->>Chroma: similarity_search_with_score
    Chroma-->>Service: passages, metadata, distances
    Service-->>Learner: passage + source + page + distance
```

## Day 33 retrieval and answer sequence

```mermaid
flowchart TD
    Q[Original question] --> V[Dense vector search]
    Q --> B[BM25 keyword search]
    V --> F[Reciprocal Rank Fusion]
    B --> F
    F --> R[Optional CrossEncoder reranking]
    R --> C[Format chunks with source and page]
    Q --> P[Grounded prompt]
    C --> P
    P --> M[Gemini chat model]
    M --> O[Answer with citations]
```

Dense and BM25 rankings are combined by rank rather than raw score because the scores are on different scales. The cross-encoder is applied only to the small retrieved candidate set; it is not used to scan the full collection.

## Day 34 enterprise retrieval and graph flow

```mermaid
flowchart TD
    A[HR / Claims / Security Markdown] --> B[Parse flat metadata header]
    B --> C[Chunk while copying metadata]
    C --> D[Chroma collection]
    Q[Search query] --> R[Build relevance AND filter]
    R --> S[Add app-controlled allowed-group condition]
    D --> T[Filtered vector search]
    S --> T
    T --> U[Passages and source IDs]
    H[Session history for one session ID] --> V[Contextualize follow-up query]
    V --> T
    Q --> W[Original question retained for answer prompt]
    U --> X[Grounded answer with citations]
    W --> X
    G[Hand-checked evidence triples] --> Y[neighbors / shortest_path]
    Y --> Z[Graph answer and source]
```

Conversation history exists only in the current process. The graph triples are small and manually checked against the example documents. The demo's allowed-group list is fixed in application code; production code would derive it from authenticated user identity.

## Day 35 agent tool loop

```mermaid
sequenceDiagram
    actor Learner
    participant Model as Gemini
    participant Agent as agent.py
    participant Tool as Registered Python tool
    Learner->>Agent: Question
    Agent->>Model: Prompt and declared tool schemas
    Model-->>Agent: Tool name and arguments, or direct answer
    Agent->>Agent: Validate name and Pydantic arguments
    Agent->>Tool: Execute approved function
    Tool-->>Agent: Structured result
    Agent->>Model: Tool result message
    Model-->>Agent: Final answer or next bounded call
    Agent-->>Learner: Answer and complete trace
```

`workflow.py` separately compiles a LangGraph with a typed state, route node, policy/coverage branches, a shared response node, and an end node. The graph has fixed application logic; Gemini is not used to select its branch.

## Day 36 state, tool, and planning flows

`day36_stateful.py` compiles the ticket graph with or without `MemorySaver`. The `messages` reducer appends turns, the custom tag reducer appends unique labels, and plain `priority` and `stage` fields are overwritten with each new value. Each checkpoint is keyed by `thread_id`.

```mermaid
flowchart TD
    I[Incoming HumanMessage] --> A[Intake]
    A --> C[Classify last customer message]
    C -->|urgent| X[Escalate]
    C -->|normal| N[Auto answer]
    X --> E[END]
    N --> E
    E -. save merged state for thread_id .-> M[MemorySaver]
```

`day36_agent.py` covers the updated agent/tool and bounded-planning assignments with deterministic local samples. Tool calls use LangGraph's `ToolNode`; tool results return as `ToolMessage` values, then the agent either calls the next tool or ends with a response. A separate plan runner validates allowed tool names and the maximum number of steps before execution, records every step's status, and never executes plan text as code.

```mermaid
flowchart LR
    R[Request in typed state] --> A[Agent with bound tools]
    A -->|tool request| T[ToolNode]
    T --> M[Record ToolMessage and trace]
    M --> A
    A -->|final text| F[Finish]
    A -->|maximum steps| S[Safe stop]
    P[Structured plan] --> V[Validate allow-list and step count]
    V --> X[Execute deterministic tools]
    X --> O[Record complete or failed status]
```

## Day 37 supervisor and worker flow

The three workers always return to the Supervisor through `Command`. The Supervisor uses missing state fields to decide the next worker, so the preloaded-facts example bypasses Researcher. A second graph intentionally loops to demonstrate that LangGraph's recursion limit stops non-terminating paths. The notebook demonstrates a deterministic offline three-agent assignment; it does not add long-term memory or cross-thread recall to the incremental project.

```mermaid
flowchart LR
    S[Supervisor] -->|facts empty| R[Researcher]
    S -->|findings empty| A[Analyst]
    S -->|report empty| W[Writer]
    S -->|report exists| E[END]
    R --> S
    A --> S
    W --> S
```

## What Chroma retains

The local collection stores each chunk's text payload, its metadata, and vector/index information needed for similarity search. The API key is not part of the collection. The database is rebuildable from source documents and settings, so this project ignores the generated `data/chroma/` folder in Git.

## Error handling

- A missing folder or unsupported single-file type raises an actionable error.
- One unreadable file does not prevent other supported files from being ingested; its error appears in the report.
- If no documents load successfully, ingestion stops rather than reporting success.
- Empty queries and invalid result limits are rejected before calling Gemini.
- Unsupported chunking choices and invalid size/overlap combinations are rejected immediately.

