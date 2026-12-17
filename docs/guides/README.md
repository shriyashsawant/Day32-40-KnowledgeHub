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

## Refactor notes

The following guides preserve concepts from earlier standalone examples. Their original lesson modules and notebooks were removed; each guide points to the current implementation where applicable:

- [Tool calling](tool_calling.md)
- [State and tools](state_and_tools.md)
- [Deterministic agent team](agent_team.md)

## Start the application

Build the PDF index, then run the services in separate terminals:

```bash
python -m scripts.ingest_claims_pack
python -m uvicorn knowledge_hub.api.api:app --host 127.0.0.1 --port 8001
```

```bash
python -m streamlit run scripts/streamlit_app.py
```

Port 8000 is also supported when it is free. Set `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000` before launching Streamlit if the API uses that port.

Everything in the claims pack is synthetic. The local API is unauthenticated and is for training use only.
