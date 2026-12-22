# KnowledgeHub evaluation map

This page is the index for the project’s evaluation guides. The guides separate retrieval, generated-answer quality, operating cost, full-pipeline behavior, and access/reliability checks because success in one area does not prove success in another.

| Area | Guide | What it answers |
|---|---|---|
| Retrieval | [Retrieval evaluation](evaluation/retrieval.md) | Did the right allowed documents appear, and were restricted documents excluded? |
| Generation and RAGAS | [Generation evaluation](evaluation/generation.md) | Was the answer grounded in retrieved passages and consistent with expected facts? |
| FinOps | [FinOps evaluation](evaluation/finops.md) | What cost, token use, and latency should be measured—and what the app does not record yet. |
| Full pipeline | [Pipeline evaluation](evaluation/pipeline.md) | Did intake, assessment, reviewer decision, and persistence work end to end? |
| Observability and auditability | [Observability evaluation](evaluation/observability.md) | Can one trace an API request and reconstruct a reviewer decision without logging private prompts? |
| Other controls | [Security, reliability, and human review](evaluation/other.md) | Did permissions, failure handling, citations, and human decision boundaries hold? |

The benchmark source is [`rag_golden_questions.json`](../data/KnowledgeHub_Synthetic_Data_Pack/evaluation/rag_golden_questions.json). Its synthetic examples are for development and do not establish production quality.
