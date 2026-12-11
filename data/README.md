# Synthetic dataset source and handling

This project uses the cleaned, explicitly fictional KnowledgeHub dataset pack from the user's requested source repository:

- [KnowledgeHub_Cleaned_Synthetic_Data_Pack.zip](https://github.com/Pavan-gs/ai-services-bbsr/blob/main/Projects/KnowledgeHub_Cleaned_Synthetic_Data_Pack.zip)
- Original repository: [Pavan-gs/ai-services-bbsr](https://github.com/Pavan-gs/ai-services-bbsr/tree/main/Projects)

The pack README says its insurer, policies, claims, people, procedures, and case histories are fictional and intended for software-engineering practice. `structured_data/claims.json`, `policies.json`, `coverage_rules.json`, and `agent_scenarios/claim_workflow_scenarios.json` provide the local sample records used by project phase and 37.

The pack includes both PDF documents and matching TXT mirrors. Follow the pack's instruction to ingest the PDFs only; TXT copies are for inspection and debugging, not a second document corpus. The project phase/37 exercises read structured JSON records directly and do not ingest either file format.

Historical claim summaries are contextual examples. They do not override policy wording. The sample coverage tool returns `needs_review` for potentially covered claims and is a teaching rule set, not a real coverage decision.
