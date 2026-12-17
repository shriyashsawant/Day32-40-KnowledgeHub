# KnowledgeHub feature guides

For the recommended end-to-end reading order, start at the [documentation index](../README.md). These guides go deeper on individual features.

For the business story, personas, and access behavior, see [Project, data, roles, and access](../project_roles_data_and_access.md). For a direct map from claim responsibilities to code and data, see [Business logic to technical map](../business_logic_to_technical_map.md).

## Topics

- [Local tool routing](local_tool_routing.md) — the live LangGraph agent/tool/answer path.
- [Claims review](claims_review.md) — the separate preliminary-assessment and reviewer workflow.
- [Document ingestion](document_ingestion.md)
- [Retrieval and grounded answers](retrieval_and_answers.md)
- [Metadata and conversation context](metadata_and_conversation.md)
- [Reliability](reliability.md)

## Learning concepts

These guides explain the live tool-calling and state patterns. The agent-team page is conceptual only; the app does not use a multi-agent team.

- [Tool calling](tool_calling.md)
- [State and tools](state_and_tools.md)
- [Deterministic agent team](agent_team.md)

## Start the application

Build the PDF index once, then start the API and Streamlit together:

```bash
python -m scripts.ingest_claims_pack
./run.sh
```

Press Ctrl+C to stop both. To run them separately or use port 8000, see the [release guide](../release_guide.md).

Everything in the claims pack is synthetic. The local API is unauthenticated and is for training use only.
