# Local tool routing

This repository does not use MCP. Python tries explicit commands in `src/knowledge_hub/api/direct.py` first. Other questions use one small LangGraph tool-calling agent with typed deterministic Python tools; it does not use nested worker agents or a custom supervisor.

Explicit commands first go to `api/direct.py` for local record lookup, rules, arithmetic or PDF keyword search. See the [command examples](../../README.md#when-does-chat-use-gemini). Other questions follow this flow:

1. The agent receives the system context, rolling summary, recent conversation, and current question.
2. Gemini calls bound tools when data or evidence is needed.
3. A LangGraph `ToolNode` executes the selected deterministic function and adds its `ToolMessage`.
4. Gemini writes a grounded answer from the tool results.

The graph's `messages` state uses LangGraph's `add_messages` reducer. The agent may make another tool call after seeing a result, subject to a graph recursion limit.

General coverage questions such as “My car’s front bumper is damaged—what policy covers it?” use policy-document retrieval and do not require a claim ID. The response should explain general terms and caveat that exact claim coverage depends on the individual policy, incident date, exclusions, and review. Deterministic claim coverage is used when the user provides a claim ID. An explicit request for policy IDs returns IDs only.

In the bundled examples, accidental bumper damage may be considered under comprehensive cover within the active policy period for a sudden accidental event, subject to exclusions and inspection (`POL-001`, `POL-003`). Third-party-only cover does not cover the policyholder's own vehicle damage (`POL-002`).

“What are all the claims?” lists the synthetic records available to the selected role. “What are my claims?” returns only registered claims associated with the selected demo customer when the customer persona is selected.

Repair estimates use the rate card. If vehicle type is missing, ask only for hatchback, sedan, or SUV. Use `moderate` severity by default; do not ask the user for severity or require a policy/claim ID for an estimate.

PDF evidence comes from Chroma; claim, policy, coverage, and rate-card data come directly from JSON/SQLite. Common damage labels with spaces or hyphens are normalized to labels such as `fire_damage`. Chat transcripts and rolling summaries are in `data/knowledgehub_chat.sqlite`; after 20 unsummarized messages, the summary is refreshed while the full transcript remains.

Run PDF ingestion and the local services as shown in the project README. The browser posts to FastAPI; it does not invoke the model or retrieve documents directly.
