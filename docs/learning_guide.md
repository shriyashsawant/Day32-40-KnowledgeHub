# KnowledgeHub implementation guide

This guide introduces the project by feature rather than by course schedule.

1. **Load documents** — read PDFs, text, and Markdown; normalize source metadata; split and index the content.
2. **Retrieve evidence** — search indexed sources, combine semantic and keyword results, and cite evidence in answers.
3. **Track context** — apply metadata filters and short-lived conversation context to follow-up questions.
4. **Use tools** — validate model-proposed tool calls and execute only registered functions.
5. **Coordinate workflows** — use typed state, bounded routing, and agent workers for multi-step tasks.
6. **Review claims** — prepare a preliminary assessment, pause for a human decision, and retain an audit record.

The guides in [the topic index](guides/README.md) explain these parts and point to the related source files. The [release guide](release_guide.md) covers local operation and checks.

## Main application flow

```text
Documents → index → retrieve evidence → chat answer
Claims JSON → deterministic tools → preliminary assessment
                                      ↓
                                human review → audit
```

Structured JSON is authoritative for claim and coverage facts. Retrieved documents provide supporting evidence, not a substitute for those records. All included claim data is synthetic.
