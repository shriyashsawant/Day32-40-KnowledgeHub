# KnowledgeHub technical guide

## Runtime architecture

Streamlit sends chat turns to FastAPI `/chat`. Python tries explicit commands in `src/knowledge_hub/api/direct.py` first. Other questions use one small LangGraph
tool-calling agent in `src/knowledge_hub/api/chat.py`:

1. Gemini is bound to a small set of typed tools.
2. The agent chooses a tool when needed; LangGraph routes tool calls to the
   deterministic Python tool node and returns tool results to the model.
3. The model writes a concise grounded answer with citations.

The graph state uses `messages: Annotated[list, add_messages]`. There are no
separate worker agents or custom supervisor/intent-planning graph.

```mermaid
flowchart LR
  UI[Streamlit] --> API[FastAPI /chat]
  API --> Agent[LLM bound to typed tools]
  Agent -->|tool call| Tools[Deterministic Python ToolNode]
  Tools -->|ToolMessage| Agent
  Agent -->|final answer| API --> UI
  History[(SQLite transcript + summary)] <--> API
```

For general questions such as “My car’s front bumper is damaged—what policy
covers it?”, the agent can call policy-document retrieval without requiring a
claim ID. The answer describes general wording (for example, accidental damage
under comprehensive cover) and should note applicable conditions such as the
active policy period, exclusions, and inspection. A claim-specific determination
still requires the relevant policy and incident details. A deterministic
coverage check is used when a claim ID is supplied. Policy IDs are listed only
when explicitly requested; that path returns IDs only, not claim records or
policy fields.

“What are all the claims?” lists the synthetic claims available to the selected
role. “What are my claims?” is scoped to registered claims for the selected
demo customer ID when using the customer persona; it does not include other
customers' records or infer a real identity.

For the bundled sample wording, accidental front-bumper damage may be
considered under comprehensive cover when it occurs during the active policy
period and results from a sudden accidental event, subject to exclusions and
inspection (`POL-001`, `POL-003`). Third-party-only cover does not cover damage
to the policyholder's own vehicle (`POL-002`). These are fictional training
examples, not a decision about an individual policy.

Repair estimates use the rate card. If the user supplies a damage type but no
vehicle type, chat asks for a vehicle class (hatchback, sedan, or SUV). Severity
defaults to `moderate`; the user is not asked to provide it. A policy or claim
ID is not needed for this indicative estimate.

The application is a local synthetic-data demo, not an authenticated claims
system. The selected role and customer ID are demo context, not verified
identity.

## Data and ingestion

Run `python -m scripts.ingest_claims_pack` to ingest the PDF originals listed by
the dataset manifest. The script rebuilds the `knowledgehub_claims` Chroma
collection and verifies retrieval. Structured JSON is not embedded:

- `claims.json`, `policies.json`, `coverage_rules.json`, and `rate_card.json`
  provide exact records and deterministic calculations.
- Intake submissions and registered claims are stored separately in
  `data/knowledgehub_intake.sqlite`.
- Policy, SOP, and reviewer-only historical-claim passages are indexed in
  Chroma with source metadata.

## Retrieval and access filtering

The document search uses dense Chroma retrieval plus BM25 keyword search and
Reciprocal Rank Fusion. Customer and claims-officer searches include policy and
SOP sources; reviewer searches may also include historical-claim sources.
Retrieved passages carry document IDs and sections/pages for citations.

## Chat context and summaries

`data/knowledgehub_chat.sqlite` stores the complete transcript, session mapping,
rolling summary, and the message ID through which the summary is current. The
API receives the session ID and provides the LLM with the summary plus the most
recent 20 messages. When 20 new, unsummarized messages accumulate, Python
retains the last 12 claim and policy ID mentions; the original messages are retained for chat history.

The agent may make one or more model/tool turns depending on the question.
The ID summary uses zero model calls. Older free-form context can fall outside the recent window.
Tool execution itself is deterministic Python. General coverage questions
without an explicit claim or policy ID use policy-document retrieval rather
than another claim's record.

## Assessment and persistence

Claims assessment is a separate LangGraph workflow:

```text
load_claim -> check_policy -> retrieve_evidence -> calculate_estimate
-> prepare_report -> interrupt for reviewer -> apply decision
```

It uses LangGraph's SQLite `SqliteSaver` in
`data/knowledgehub_checkpoints.sqlite`, keyed by execution/thread ID, so paused
assessment state can resume after an application restart. Review decisions and
audit events are stored separately in `data/knowledgehub_reviews.sqlite`.

| Store | Contents |
|---|---|
| `data/chroma/` | Rebuildable document vectors and metadata |
| `data/knowledgehub_chat.sqlite` | Full chat transcripts and rolling summaries |
| `data/knowledgehub_intake.sqlite` | Customer submissions and registered claims |
| `data/knowledgehub_checkpoints.sqlite` | Assessment graph checkpoints |
| `data/knowledgehub_reviews.sqlite` | Review requests, decisions, and audit data |

## Local startup and checks

```bash
python -m pip install -e .
python -m scripts.ingest_claims_pack
./run.sh
python -m pytest -q
```

`run.sh` starts both backend and frontend; press Ctrl+C to stop both. Set
`GOOGLE_API_KEY` for Gemini-backed chat and embeddings. Streamlit defaults to
`http://127.0.0.1:8001`.

All records are fictional. Coverage and estimates are educational examples,
not final insurance decisions. Do not expose the unauthenticated demo API
publicly or use it with real customer information.
