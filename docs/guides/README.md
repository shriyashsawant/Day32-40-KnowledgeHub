# KnowledgeHub guides

Guides follow the project from document ingestion through retrieval, tools, and human-reviewed claim assessment. The code uses descriptive module names; course numbering is retained in the separate learning history where relevant.

For a visual overview of the story, data, user personas, technical role mapping, and RBAC limitations, see [Project, data, roles, and access](../project_roles_data_and_access.md).

## Topics

- [Document ingestion](document_ingestion.md)
- [Retrieval and grounded answers](retrieval_and_answers.md)
- [Metadata and conversation context](metadata_and_conversation.md)
- [Tool calling](tool_calling.md)
- [State and tools](state_and_tools.md)
- [Agent team](agent_team.md)
- [Local tool routing](local_tool_routing.md)
- [Reliability](reliability.md)
- [Claims review](claims_review.md)

## Start the application

Build the PDF index, then run the services in separate terminals:

```bash
python -m scripts.ingest_claims_pack
python -m uvicorn knowledge_hub.api:app --host 127.0.0.1 --port 8001
```

```bash
python -m streamlit run scripts/streamlit_app.py
```

Port 8000 is also supported when it is free. Set `KNOWLEDGEHUB_API_URL=http://127.0.0.1:8000` before launching Streamlit if the API uses that port.

Everything in the claims pack is synthetic. The local API is unauthenticated and is for training use only.
