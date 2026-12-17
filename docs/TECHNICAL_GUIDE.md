# Technical reading guide

Use the [architecture](ARCHITECTURE.md) for implementation details and the [walkthrough](SME_WALKTHROUGH.md) for a demo. Follow one request at a time.

| Request | First file | Next step |
|---|---|---|
| Show the pages | [Streamlit entry](../frontend/app.py) | [Page modules and API client](../frontend/ui/) |
| Check coverage | [Chat tools](../backend/src/knowledge_hub/chat/tools.py) | [Policy rules](../backend/src/knowledge_hub/claims/claims_service.py) |
| Explain policy wording | [Chat loop](../backend/src/knowledge_hub/chat/chat.py) | [Retrieval](../backend/src/knowledge_hub/retrieve/retrieval.py) and [citation handling](../backend/src/knowledge_hub/sources.py) |
| Prepare or decide a review | [API](../backend/src/knowledge_hub/api/api.py) | [Assessment graph](../backend/src/knowledge_hub/claims/assessment.py) and [review ledger](../backend/src/knowledge_hub/data/reviews.py) |
| Inspect the shared SQLite tables | [Engine and sessions](../backend/src/knowledge_hub/data/database.py) | [Persistence](ARCHITECTURE.md#9-persistence-and-data-ownership) |
| Measure evidence quality | [Evaluation guide](evaluation.md) | [Claims benchmark](../backend/scripts/evaluate_claims.py) |
