# Day 32 to Day 40: the incremental learning flow

This page ties the same KnowledgeHub codebase together across nine learning days. Days 32–37 follow the inspected portal exercises. Days 38–39 use the matching project-guide labs for MCP and reliability. Day 40 packages the synthetic claims flow, review pause/resume, release checks, API, and operating notes.

For a beginner-friendly explanation of what each day implements and why, start with [the nine day guides](DAYS/README.md).

## Course-to-project roadmap

| Day | Increment in the same project | Code or evidence added | Status |
|---|---|---|---|
| 32 | Load, normalize metadata, compare chunking, embed with Gemini, persist in Chroma, reopen, retrieve with provenance | `src/knowledge_hub/`, the three experiment notebooks, local sample docs, and ingestion/search commands | Implemented from the updated lab |
| 33 | Build grounded RAG answers; compare dense and BM25 retrieval, fuse rankings with RRF, rerank candidates with a cross-encoder, and evaluate | `retrieval.py`, `reranking.py`, `rag.py`, `evaluation.py`, `answer_judge.py`, CLI commands, and a five-query golden set | Implemented from the updated lab |
| 34 | Add metadata-filtered multi-source retrieval, session-aware follow-ups, and a small graph lookup | `metadata.py`, `conversation.py`, `graph.py`, three enterprise sample groups, and `scripts/day34_demo.py` | Implemented from the updated lab |
| 35 | Add typed business tools, a bounded Gemini tool loop, and a compiled conditional LangGraph workflow | `business_tools.py`, `agent.py`, `workflow.py`, and `scripts/day35_demo.py` | Implemented from the updated lab |
| 36 | Demonstrate typed reducer state and checkpointing, a two-tool LangGraph loop, and a bounded action plan with safe stop paths | `day36_s01.ipynb`, `day36_stateful.py`, `day36_agent.py`, `tests/test_day36_agent.py` | Implemented against the updated Day 36 assignment set |
| 37 | Coordinate three offline worker agents with a supervisor, streaming trace, and recursion guard | `day37_s01.ipynb`, `day37_team.py` | Implemented from the updated lab |
| 38 | Discover and invoke claim, coverage, and knowledge tools over a separate MCP process; run bounded cited research | `scripts/day38_mcp_server.py`, `scripts/day38_mcp_client.py`, `src/knowledge_hub/day38_mcp_tools.py`, `docs/DAY_38_39.md` | Implemented; local stdio exchange and research flow exercised |
| 39 | Add bounded transient retries, timeouts, idempotent review request, safe progress, citation fallback, and a small ADK comparison | `src/knowledge_hub/day39_reliability.py`, `src/knowledge_hub/day39_adk_agent.py`, `scripts/day39_adk_demo.py`, `docs/DAY_38_39.md` | Implemented; offline acceptance tests pass; live ADK call needs an API key |
| 40 | Consolidate the increments into a reproducible synthetic claims assessment and human review demo | `day40_release.py`, `day40_api.py`, release scorecards, Docker packaging, and `docs/DAY_40_RELEASE.md` | Implemented and locally verified against the project guide |

## Daily flow

```mermaid
flowchart LR
    D32[Day 32: ingest and persist documents] --> D33[Day 33: retrieve, ground answers, evaluate]
    D33 --> D34[Day 34: extend the same project]
    D34 --> D35[Day 35: extend and demonstrate]
    D35 --> D36[Day 36: typed state, tools, bounded planning]
    D36 --> D37[Day 37: three-agent supervisor team]
    D37 --> D38[Day 38: MCP tools and bounded research]
    D38 --> D39[Day 39: reliability, safe events, ADK comparison]
    D39 --> D40[Day 40: consolidate and explain]
```

## Day 32 assignment flow and acceptance map

### Assignment 32.1: inspect and normalize enterprise documents

Input: PDF, TXT, or Markdown files. Output: LangChain `Document` records with original text and normalized `source_id`, `file_name`, and `page_number` metadata. A bad file is reported in `failures` and is never counted as ingested.

### Assignment 32.2: compare chunking strategies

The recursive strategy uses separators in this order: paragraph, line, word, then character. It accepts configurable chunk size and overlap. The semantic experiment embeds adjacent sentences and starts a new chunk when cosine similarity falls below a configurable threshold. Sentence vectors are used only to decide boundaries; the final stored chunks are embedded again as one vector per chunk by Chroma's embedding function.

Inspect `notebooks/02_chunking_comparison.ipynb` for chunk counts, lengths, and the trade-offs. A semantic threshold is a teaching experiment, not a universal quality score: it can split a condition from an exception, depends on the embedding model, and adds API cost.

### Assignment 32.3: create and persist a vector collection

The service builds one Gemini vector per final chunk, writes chunk text and metadata to the persistent Chroma collection, opens that collection again, and runs a verification search. `scripts/search.py` embeds a question with the same model and prints its passage, source, page, and distance.

## Day 33 assignments and acceptance map

### Assignment 33.1: build the baseline grounded RAG chain

`src/knowledge_hub/rag.py` uses LangChain's runnable composition to pass two separate fields: the unchanged original question and the formatted retrieved context. The prompt tells Gemini to use only this evidence, say when it is insufficient, and cite source and page. The result includes the answer, citations, and the exact retrieved chunks for debugging.

### Assignment 33.2: compare dense and sparse retrieval with RRF

`retrieval.py` runs vector similarity over Day 32's Chroma collection and keyword search with BM25. The sparse index is deliberately rebuilt from the small local collection for clarity. `reciprocal_rank_fusion` combines the ordered lists using rank contributions, deduplicates identical passages, and does not compare uncalibrated dense and BM25 scores.

### Assignment 33.3: rerank candidates and measure retrieval

`reranking.py` loads a sentence-transformers CrossEncoder only when requested. It scores each original-question and passage pair and reorders the short hybrid candidate list. The evaluation runner compares dense, sparse, hybrid RRF, and hybrid plus reranking with Recall@K, MRR, MAP, and latency over the provided five-query set. Source-free questions stay in the Q&A demo but are skipped by source-retrieval metrics.

The optional `--answer-quality` runner asks Gemini to judge faithfulness and answer relevance for the dense baseline and hybrid-plus-reranker answer. This is a lightweight LLM-as-judge exercise rather than a calibrated RAGAS score; keep the same examples and model settings when comparing results.

## Day 33 end-to-end flow

```mermaid
flowchart TD
    Q[Original question] --> D[Dense Chroma retrieval]
    Q --> S[BM25 keyword retrieval]
    D --> R[RRF rank fusion and deduplication]
    S --> R
    R --> X[Cross-encoder over short candidate list]
    X --> C[Format context with source and page]
    C --> P[Prompt with original question]
    Q --> P
    P --> G[Gemini grounded answer]
    G --> A[Answer plus citations]
    D --> E[Compare Recall@K, MRR, MAP and latency]
    S --> E
    R --> E
    X --> E
```

## Proposed integration contract for Days 34–40

- Keep the Day 32 `Document` metadata keys stable so later steps can cite sources.
- Keep one project root and the user's global Python 3.13 installation; do not fork separate daily copies or create virtual environments.
- Prototype a day's lesson in a notebook, then move only the clear reusable logic into `src/`.
- Add one normal example and a relevant edge/failure example for each new increment.
- Record each lesson title and actual acceptance criteria in this table before calling that increment complete.

## Day 34: Enterprise retrieval, session follow-ups, and graph evidence

### Assignment 34.1 — multi-source metadata filters

The enterprise sample corpus has three groups (`hr`, `claims`, and `security`) under `sample_docs/enterprise/`. Flat Markdown front matter carries `source_group`, `document_type`, `effective_date`, `department`, and `access_level`. The Markdown loader removes that header from page text and preserves the fields as Chroma metadata through chunking and ingestion.

`metadata_search` supports an AND combination of exact-match relevance conditions. If the caller supplies `allowed_groups`, the service also adds a required source-group gate. The sample business tools choose that allowlist in application code; a model cannot add or remove groups. Tests cover missing access scopes, invalid fields, and metadata query forwarding.

The allowlist is a teaching boundary, not production identity management. A real service must derive groups from a verified authenticated principal and apply authorization before returning text. A relevance filter helps find useful records; it does not grant permission.

### Assignment 34.2 — session-scoped conversational retrieval

`ConversationStore` keeps a short list of user and assistant turns per session ID. `contextualize_query` adds the latest user question only when the follow-up has a simple unresolved reference such as “that.” `answer_in_session` uses that contextualized string for retrieval and passes the unchanged original question to the grounded answer chain. Different IDs have separate histories; the in-memory store resets when the process stops.

The Day 34 demo compares the original follow-up with the contextualized retrieval query and prints the selected source citations. It does not add cross-session or long-term memory.

### Assignment 34.3 — source-backed graph proof of concept

`graph.py` holds a few hand-checked entity/relation/evidence triples from the sample documents. `neighbors` and `shortest_path` are two reproducible traversals. `graph_answer` formats relationship evidence with its original source. The demo compares graph output with ordinary vector results for the same support-role question.

This small graph is not an automated extraction pipeline or a graph database. Knowledge graphs store explicit entities and relations; GraphRAG retrieves or summarizes documents through graph structure; Knowledge Graph Memory is a memory design that stores conversation facts in graph form. The course demo implements only the first, small data structure and one graph-assisted answer.

### Day 34 flow

```mermaid
flowchart TD
    A[Three metadata-tagged document groups] --> B[Load Markdown front matter]
    B --> C[Chunk and persist metadata in Chroma]
    C --> D[Apply AND relevance filters]
    D --> E[Apply app-controlled allowed-group gate]
    E --> F[Return passages with source provenance]
    G[Session ID and short history] --> H[Contextualize a follow-up for retrieval]
    H --> D
    G --> I[Keep original question for answer generation]
    F --> J[Grounded answer and citations]
    K[Hand-checked source triples] --> L[Neighbors / BFS path]
    L --> M[Relationship answer with source evidence]
    F --> N[Compare vector-only and graph result]
```

## Day 35: tool-enabled assistant and state workflow

### Assignment 35.1 — fixed workflow compared with an agent

`run_fixed_workflow` performs a predetermined normalize, classify, lookup, and format sequence. `run_tool_assistant` lets Gemini choose whether to call a tool. Its trace distinguishes `model_tool_call` from `application_execution` and `tool_result`. The assistant has a configurable model-call limit, between one and ten, with a default of three.

### Assignment 35.2 — typed business tools

`business_tools.py` declares Pydantic input models and four small tools: KnowledgeHub source search, a synthetic policy lookup, deterministic delayed-baggage coverage, and a calculator. Gemini may propose a call, but only the application looks up a registered tool, validates its input, executes Python, and returns a serialized result. Missing or malformed arguments and unavailable tool names become controlled errors.

The claim coverage rule is synthetic and deliberately says that a real claim still needs human review. The `knowledge_search` tool uses an application-controlled demo scope that excludes the restricted security group.

### Assignment 35.3 — compiled LangGraph workflow

`workflow.py` defines a `TypedDict` state, four small nodes, a conditional edge after the route node, and a compiled graph invoked with a question plus optional sample claim fields. Its trace prints the selected path and final state. The graph workflow is deterministic; it demonstrates explicit state routing and is separate from the model-selected tool loop.

### Day 35 incremental project and acceptance evidence

`scripts/day35_demo.py` runs the assistant, the fixed workflow, and the LangGraph workflow. The registered tools cover the required RAG question and deterministic tool requests. Offline tests exercise direct no-tool answers, valid calculator calls, missing arguments, unknown tool names, and the maximum-step guard without making API calls.

```mermaid
sequenceDiagram
    actor User
    participant Model as Gemini with declared tools
    participant App as KnowledgeHub application
    participant Tool as Validated Python function
    User->>Model: Original request
    Model-->>App: Tool name plus JSON arguments
    App->>App: Check the allowlist and Pydantic schema
    App->>Tool: Execute the selected function
    Tool-->>App: Structured result
    App->>Model: Tool result message
    Model-->>User: Final answer or another bounded tool request
```

The LangGraph workflow follows a different fixed path:

```mermaid
flowchart LR
    S[Typed input state] --> R[Route node]
    R -->|claim| C[Coverage node]
    R -->|policy| P[Policy lookup node]
    C --> O[Response node]
    P --> O
    O --> E[End]
```

## Day 36: stateful agent, tools, and bounded planning

The portal's updated Day 36 set asks for three linked assignments, so the day now has three small examples rather than only a state/checkpoint demo.

### Assignment 36.1 — typed state and reducers

`day36_stateful.py` defines `TicketState`: messages use LangGraph's `add_messages` reducer, tags use the named `merge_unique_tags` reducer, and priority/stage use the default latest-value overwrite. `build_ticket_graph` compiles the same intake → classify → conditional handler graph with or without `MemorySaver`. The notebook invokes multiple turns on a shared thread and a separate thread, then prints the merged state and checkpoint history. This meets the state/reducer exercise while keeping the state visible and free of hidden globals.

### Assignment 36.2 — tool loop and conditional routing

`day36_agent.py` binds two tools over the cleaned synthetic claims pack to an offline model-shaped adapter, then compiles an agent → `ToolNode` → result recorder → agent graph. One tool reads a claim by ID; the second joins the claim to its policy and applies the provided deterministic date/type rules. The agent routes a plain response to `finish`, and tool requests back to the agent after their `ToolMessage` results are added. A small explicit step budget routes to a safe stop. Unknown claim IDs return a controlled JSON error as tool output, so the notebook demonstrates failure without a live model or network call.

### Assignment 36.3 — bounded plan-and-execute

`run_bounded_plan` accepts a list of structured `{action, input}` steps, validates the complete plan against the two approved dataset tool names and a maximum length, then records `running`, `complete`, or `failed` for each step. It stops on a failed step and never interprets plan text as Python. `compare_plan_to_fixed_sequence` runs the same deterministic actions both ways to show that the plan provides inspection and validation around the same small sequence of tools.

### Day 36 integrated project evidence

`day36_s01.ipynb` prints the compiled agent graph and demonstrates one-tool, two-tool multi-step, no-tool, unknown-order failure, and step-limit requests. It also compares a structured two-action plan against a fixed sequence and prints the step statuses. The ticket graph and agent graph are deliberately separate teaching flows: the first isolates reducer/checkpointer behavior, while the second isolates tool routing and planning. The sample data and mock model are deterministic; live model integration is an optional next step, not required for reproducing this evidence.

```mermaid
flowchart TD
    A[Typed request state] --> B[Agent with two bound tools]
    B -->|tool call| C[ToolNode]
    C --> D[Record ToolMessage and trace]
    D --> B
    B -->|plain response| E[Finish]
    B -->|step limit| F[Safe stop]
    G[Structured plan] --> H[Validate allowed actions and size]
    H --> I[Run fixed deterministic tools]
    I --> J[Record step status and result]
```

`MemorySaver` in the 36.1 exercise is in-memory for the lesson and resets when the Python process stops. The 36.2/36.3 tools read the fictional structured data pack described in [data/README.md](../data/README.md); their deterministic training rules do not make real coverage decisions.

## Day 37: three-agent research and report team

`day37_team.py` defines a shared `TeamState` and an append-only `log` reducer. The Researcher pulls claim, linked policy, and expected routing evidence from the cleaned synthetic pack. The Supervisor checks which fields are empty and sends work to Researcher, Analyst, then Writer; each worker returns control to the Supervisor with a `Command`, and only the Supervisor ends the graph. `day37_s01.ipynb` prints the handoff transcript, streams node updates, runs a second scenario with preloaded facts to prove Researcher is skipped, and catches `GraphRecursionError` from an intentionally looping graph. The separate optional network/handoff, human approval, and memory exercises remain distinct portal labs; the Incremental Project uses the basic supervised flow and this dataset without adding cross-thread memory or recall.

```mermaid
flowchart LR
    S[Supervisor checks state] -->|facts missing| R[Researcher]
    S -->|facts exist, findings missing| A[Analyst]
    S -->|findings exist, report missing| W[Writer]
    S -->|report exists| E[END]
    R --> S
    A --> S
    W --> S
```

The agents use deterministic sample text and make no network or model calls. This keeps the notebook repeatable while focusing on state-based orchestration and handoffs.

