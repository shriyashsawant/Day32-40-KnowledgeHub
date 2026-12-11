# KnowledgeHub documentation

Use this index in order for a project walkthrough, or jump to a topic guide.

## 1. Understand the project

1. [Project story, data, roles, and access](project_roles_data_and_access.md) — what the demo models, its fictional data, three personas, and access limitations.
2. [Business logic to technical map](business_logic_to_technical_map.md) — follow each business responsibility to its UI, graph node, Python function, and data.

## 2. Understand the system

3. [Architecture and data flow](ARCHITECTURE.md) — components and end-to-end request paths.
4. [Technical guide](TECHNICAL_GUIDE.md) — models, graph state, worker tools, retrieval, and persistence.
5. [Decisions and known limits](DECISIONS.md) — design choices and constraints.
6. [Scope and boundaries](ADVANCED_TOPICS.md) — what is and is not production-ready.

## 3. Run and verify it

7. [Release and local operation guide](release_guide.md) — startup, ingestion, API routes, and checks.
8. [Local tools and reliability](local_tools_and_reliability.md) — tool boundaries, retries, and operational limitations.

## 4. Explore features

- [Local supervisor/worker chat routing](guides/local_tool_routing.md) — current chat graph.
- [Document ingestion](guides/document_ingestion.md)
- [Retrieval and grounded answers](guides/retrieval_and_answers.md)
- [Claims review lifecycle](guides/claims_review.md)
- [Reliability and audit](guides/reliability.md)
- [Metadata and conversation context](guides/metadata_and_conversation.md)

## 5. Learning examples

These guides describe focused examples and should not be confused with the live chat implementation:

- [Tool-calling lesson](guides/tool_calling.md)
- [State and tools lesson](guides/state_and_tools.md)
- [Deterministic agent-team lesson](guides/agent_team.md)
- [Feature-based learning guide](learning_guide.md)
- [Repository implementation audit](PAVAN_GUIDE_AUDIT.md)

All claim data is synthetic. The API has no authentication; never expose it publicly or use it with real claim or personal data.
