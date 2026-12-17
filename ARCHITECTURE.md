# KnowledgeHub Architecture

KnowledgeHub is a document-search + synthetic claims-review application. Chat uses one LangGraph tool-calling agent with deterministic tools. Claims assessment uses a separate LangGraph workflow for human-review pause/resume.

---

## 1. Architecture Overview

### Chat flow

```
Question + recent history + summary
        ↓
LLM structured intent → Python validation
        ↓
Deterministic tools (only those selected by intent)
        ↓
LLM grounded answer + citations
```

- The chat graph has one agent node and one `ToolNode`; `messages` uses `add_messages`. There are no nested worker agents or separate supervisor.
- The chat transcript is kept in SQLite. Once 20 unsummarized messages accumulate, a concise rolling summary is refreshed and stored alongside the session.

### Claims assessment flow (LangGraph with checkpointer)

```
load_claim → check_policy → retrieve_evidence → calculate_estimate →
prepare_report → await_human_review (interrupt) → apply_human_decision → END
```

The graph pauses at `await_human_review` via `interrupt()`, waiting for a `Command(resume=decision)` from a human reviewer.

---

## 2. Layered Structure

```
src/knowledge_hub/
├── config/           # settings.py        — paths, model names, chunk sizes
├── data/             # claims_data.py     — JSON reads (claims, policies, rules)
│                     # claim_intake.py    — SQLite: officer-registered claims
├── ingest/           # loaders.py         — PDF/TXT/MD → LangChain Documents
│                     # chunking.py        — split into chunks
│                     # vector_store.py    — Chroma: embed + persist
│                     # service.py         — orchestrate load → chunk → embed → persist
├── retrieve/         # retrieval.py       — dense / sparse / hybrid search
│                     # metadata.py        — metadata + access filters
│                     # rag.py             — RAG: retrieve → answer with citations
│                     # reliability.py     — citation fallback, SQLite review ledger
├── claims/           # claims_service.py  — coverage check, document search
│                     # assessment.py      — LangGraph: load → coverage → evidence → estimate → report → review
└── api/              # api.py             — FastAPI: /health, /chat, /claims/..., /reviews/..., /cases/...
    # chat.py       — Bound-tool chat agent, deterministic tools, answer and citations
```

**Dependency direction:** `config` → `data` → `ingest` → `retrieve` → `claims` → `api` (no cycles).

---

## 3. Total Tools and When They're Called

### Document tools (ingest, run once to build the index)

| Tool | Function | When called |
|------|----------|-------------|
| Load files | `ingest.loaders.load_folder(folder)` | At index-build time, reads all PDF/TXT/MD |
| Chunk | `ingest.chunking.recursive_chunks(docs, size, overlap)` | After loading, splits pages into chunks |
| Embed | `ingest.vector_store.make_embeddings()` | Gemini embedding model, one vector per chunk |
| Persist | `ingest.vector_store.replace_collection(chunks, embeddings)` | Writes chunks + vectors to Chroma |

### Retrieval tools (called on every question)

| Tool | Function | When called |
|------|----------|-------------|
| Dense search | `retrieve.retrieval.dense_search(question, k)` | Vector similarity via Chroma |
| Sparse search | `retrieve.retrieval.sparse_search(question, k)` | BM25 keyword ranking |
| Hybrid search | `retrieve.retrieval.hybrid_search(question, k)` | Reciprocal Rank Fusion of dense + sparse |
| Metadata search | `retrieve.metadata.metadata_search(question, filters, groups)` | Hybrid search + access-control filtering |

### Chat tools (deterministic functions)

| Tool | Function | When called |
|------|--------|-------------|
| Claim lookup | `claim_lookup` | Question mentions a claim ID or damage type |
| Rate-card estimate | `rate_card_estimate` | Question asks about repair cost |
| Policy lookup | `policy_lookup` | Question mentions a policy number |
| Coverage check | `coverage_check` | User provides an identified claim and asks for its rule-based status |
| Document retrieval | `document_retrieval` | User asks general policy coverage or policy/SOP wording |

The intent plan selects which deterministic functions to run. Python validates extracted identifiers and tool dependencies before dispatch.

### Claims assessment tools

| Tool | Function | When called |
|------|----------|-------------|
| Load claim | `load_claim_node` | Start of assessment |
| Check policy | `check_policy_node` | Coverage rules from JSON |
| Retrieve evidence | `retrieve_evidence_node` | PDF/SOP passages |
| Estimate | `estimate_node` | Repair cost from rate card |
| Prepare report | `specialist_report_node` | Combine into reviewer report |
| Await human review | `await_human_review_node` | Graph pauses for reviewer |
| Apply decision | `apply_human_decision_node` | Records reviewer decision |

---

## 4. Chat agent prompt

The chat uses a concise system prompt with the user role and selected demo customer context.
The model is bound to typed tools for policy-document RAG, claim/policy lookup, claim coverage,
and repair estimates. LangGraph routes tool calls through `ToolNode`; the state uses the
`add_messages` reducer. There is no separate `RequestPlan` extraction call or nested worker agent.

The model is instructed to answer from tool results, report missing information, avoid inventing
facts or citations, and treat coverage and estimates as fictional training examples.

---

## 5. How Metadata Is Added

During document ingestion (`ingest/loaders.py`):

1. **PDF loader** (`PyPDFLoader`) provides page-level metadata (`page`, `source`).
2. `load_one_file()` adds normalized provenance to every document:
   - `source_id` — relative path from project root
   - `file_name` — filename
   - `page_number` — 1-based page number
   - `source_group` — default `"customer"` (or `"public"` for legacy samples)
   - `document_type` — default `"customer_policy"`
   - `effective_date` — default `"unknown"`
   - `access_level` — default `"public"`
3. For Markdown files, front-matter (`---` blocks) is parsed into additional metadata fields.
4. `chunking.recursive_chunks()` copies all metadata to every chunk.

For the synthetic pack (`scripts/ingest_pack.py`), manifest metadata (`document_id`, `source_type`, `title`, `version`, `department`, `access_level`, lifecycle dates) is attached to every page from `data/KnowledgeHub_Synthetic_Data_Pack/metadata/document_metadata.json`.

---

## 6. Data Persistence

| Data type | Where stored | Format |
|-----------|-------------|--------|
| Document chunks + vectors | `data/chroma/` | Chroma (persistent on disk) |
| Claims review requests | `data/knowledgehub_reviews.sqlite` | SQLite |
| Claims review decisions | `data/knowledgehub_reviews.sqlite` | SQLite |
| Customer submissions | `data/knowledgehub_intake.sqlite` | SQLite |
| Chat sessions/messages | `data/knowledgehub_chat.sqlite` | SQLite |
| Structured claims/policies | `data/KnowledgeHub_Synthetic_Data_Pack/structured_data/*.json` | JSON |

The Chroma index is **rebuilt from scratch** on each ingestion run (`replace_collection` deletes existing IDs first, so no duplicates).

---

## 7. RAG and Citations

Flow: question → hybrid search (dense + sparse, RRF merged) → top-k passages → formatted with `[source, page]` citations → Gemini system prompt → answer.

If Gemini is unavailable, `retrieve/reliability.citation_fallback()` returns the retrieved citations with an "answer generation unavailable" message.

---

## 8. Error Handling

- **Missing files** → `FileNotFoundError` with a clear path message
- **Unsupported file types** → `ValueError` with the extension
- **Empty Chroma index** → `RuntimeError` telling the user to run ingestion first
- **Invalid claim/policy IDs** → `ValueError` with format guidance
- **Unauthorized roles** → `PermissionError`
- **Generation failure** → `citation_fallback()` returns citations without a generated answer
- **API layer** → FastAPI `HTTPException` with appropriate status codes (403, 404, 422, 503)

---

## 9. Checkpointing

The assessment graph uses LangGraph's SQLite `SqliteSaver`, stored in
`data/knowledgehub_checkpoints.sqlite`:
- State is saved after each node
- Graph pauses at `await_human_review_node` via `interrupt()`
- Resumes with `graph.invoke(Command(resume=decision), config)` using the same `thread_id`
- Chat context is loaded from the session's transcript and rolling SQLite summary.

---

## 10. Memory

| Type | Where | What it is |
|------|-------|------------|
| Chat context | `data/knowledgehub_chat.sqlite` | Full transcript; recent 20 messages plus a rolling summary are passed into the chat |
| Assessment workflow | `data/knowledgehub_checkpoints.sqlite` | Persistent LangGraph checkpoints for interrupt/resume |
| Long-term | `data/knowledgehub_reviews.sqlite` | Review requests and decisions (audit trail) |

Chat uses one tool-calling LangGraph loop. SQLite provides the full transcript
and the rolling summary; up to 20 recent messages are sent with that summary.
After 20 unsummarized messages, the summary is refreshed and stored while the
full transcript remains available.

---

## 11. Callbacks

No callback handlers or agent middleware are used in the chat path. Python validates the intent plan and directly executes only the selected deterministic functions.

---

## 12. Evaluation

`scripts/evaluate_golden.py` evaluates against `data/evaluation/golden_set.json`:

- 5 questions with expected source documents
- Hybrid search (top-k=5) per question
- A "hit" means at least one expected source appears in retrieved results
- Report saved to `data/evaluation/evaluation_report.json`
- Result: **4/5 hits (80%)**

Run: `python -m scripts.evaluate_golden`

---

## 13. Testing

66 tests in `tests/` (at the time of this documentation update):

| Test file | Covers |
|-----------|--------|
| `test_assessment_api.py` | Claims assessment graph, pause/resume, coverage, estimate, route, health, API endpoints |
| `test_chat_graph.py` | Intent extraction, deterministic tool dispatch, policy-document coverage routing, answer citations |
| `test_chat_history.py` | SQLite transcript, context window, and rolling summary storage |
| `test_chunking.py` | Recursive chunking, RRF |
| `test_claim_intake.py` | Customer submissions, officer registration, RBAC, graph pause |
| `test_claims_service.py` | Coverage lookup, document search, role gating |
| `test_loaders.py` | PDF/TXT/MD loading, front-matter |
| `test_metadata.py` | Access filters, metadata search |
| `test_reliability.py` | Citation fallback, review audit |
| `test_streamlit_app.py` | Streamlit UI chat and RBAC |

Run: `python -m pytest -q`

---

## 14. How to Run

```bash
# 1. Install
python -m pip install -e .

# 2. Set API key
export GOOGLE_API_KEY="your-key"

# 3. Build the index
python -m scripts.ingest_claims_pack

# 4. Start API and UI together
./run.sh

# 6. Run tests
python -m pytest -q

# 7. Run evaluation
python -m scripts.evaluate_golden
```

---

## Summary

| Component | Technology |
|-----------|-----------|
| Chat | Single LangGraph agent + bound tools + `add_messages` reducer |
| Claims assessment | LangGraph StateGraph + SQLite checkpointer + `interrupt()` / `Command(resume=...)` |
| Vector store | Chroma (persistent) + Gemini embeddings |
| Retrieval | Dense (vector) + Sparse (BM25) + Hybrid (RRF) |
| API | FastAPI |
| UI | Streamlit |
| Review ledger | SQLite |
