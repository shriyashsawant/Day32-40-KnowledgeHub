# Synthetic dataset source and handling

This project uses the cleaned, explicitly fictional KnowledgeHub dataset pack from the user's requested source repository:

- [KnowledgeHub_Cleaned_Synthetic_Data_Pack.zip](https://github.com/Pavan-gs/ai-services-bbsr/blob/main/Projects/KnowledgeHub_Cleaned_Synthetic_Data_Pack.zip)
- Original repository: [Pavan-gs/ai-services-bbsr](https://github.com/Pavan-gs/ai-services-bbsr/tree/main/Projects)

The pack README says its insurer, policies, claims, people, procedures, and case histories are fictional and intended for software-engineering practice. `structured_data/claims.json`, `policies.json`, `coverage_rules.json`, and `agent_scenarios/claim_workflow_scenarios.json` provide the local sample records used by the application.

The claims index uses the 19 PDFs in `rag_documents/`. The application seeds the SQLite claims and policies tables once from JSON. Python reads rules and rates directly from JSON.

Historical claim summaries are contextual examples. They do not override policy wording. The sample coverage tool returns `needs_review` for potentially covered claims and is a teaching rule set, not a real coverage decision.
