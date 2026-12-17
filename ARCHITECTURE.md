# KnowledgeHub architecture

See the [maintained architecture and data flow](docs/ARCHITECTURE.md) for the design, source map, storage and API contracts. For a presentation, start with the [five-minute SME demo](docs/SME_WALKTHROUGH.md).

- Every chat question goes to Gemini. Python tools look up records, calculate estimates and retrieve evidence.
- Streamlit sends review actions to FastAPI. One assessment graph handles preparation, pause and decision.
- The application keeps chat, intake, audit and checkpoint tables in `data/knowledgehub.sqlite`. SQLAlchemy opens the shared database. Previous split files are no longer read. Chroma stores the rebuildable PDF index separately.
