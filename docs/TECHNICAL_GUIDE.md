# Technical reading guide

Use the [architecture](ARCHITECTURE.md) for implementation details and the [walkthrough](SME_WALKTHROUGH.md) for a demo. Follow one request at a time.

| Request | First file | Next step |
|---|---|---|
| Show the pages | [Streamlit entry](../scripts/streamlit_app.py) | [Page modules and API client](../src/knowledge_hub/ui/) |
| Check coverage | [Chat tools](../src/knowledge_hub/chat/tools.py) | [Policy rules](../src/knowledge_hub/claims/claims_service.py) |
| Explain policy wording | [Chat loop](../src/knowledge_hub/chat/chat.py) | [Retrieval](../src/knowledge_hub/retrieve/retrieval.py) and [citation handling](../src/knowledge_hub/sources.py) |
| Prepare or decide a review | [API](../src/knowledge_hub/api/api.py) | [Assessment graph](../src/knowledge_hub/claims/assessment.py) and [review ledger](../src/knowledge_hub/data/reviews.py) |
| Inspect the shared SQLite tables | [Engine and sessions](../src/knowledge_hub/data/database.py) | [Persistence](ARCHITECTURE.md#9-persistence-and-data-ownership) |
| Measure evidence quality | [Evaluation guide](evaluation.md) | [Claims benchmark](../scripts/evaluate_claims.py) |
