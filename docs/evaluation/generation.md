# Generation and RAGAS evaluation

## What is evaluated

`evaluate_claims --generate` takes the benchmark question and passages returned by the selected retriever, then generates an answer using the standalone grounded RAG chain. It does **not** exercise the live chat agent's tool selection/conversation history or the assessment policy specialist. The policy specialist needs its own labeled claim-description/policy-match examples before it can be scored with RAGAS.

The generation prompt now tells the model to check each factual sentence against the supplied passages, remove or qualify unsupported claims, say when evidence is missing or conflicting, and cite the supporting page. This is an instruction for the model, not a formal proof that the answer is correct.

## Generate the answer set

After setting `GOOGLE_API_KEY` and building the Chroma index:

```bash
.venv/bin/python -m backend.scripts.evaluate_claims \
  --mode hybrid --role claims_reviewer --generate --delay 4.2
```

Generated reports save each answer, retrieved context, source IDs, and expected answer facts under `data/evaluation/`.

## Score with RAGAS

Install the optional evaluator dependency once:

```bash
.venv/bin/python -m pip install -e '.[evaluation]'
```

Then score a generated report:

```bash
.venv/bin/python -m backend.scripts.evaluate_ragas \
  --input data/evaluation/claims_hybrid_claims_reviewer_answers.json
```

Use `--limit 2` for a small integration check. RAGAS uses the configured Gemini chat model as the judge and Gemini embedding model for answer relevance. It writes a separate `claims_ragas_<role>.json` report.

To check citations without any extra model calls or RAGAS installation, run:

```bash
.venv/bin/python -m backend.scripts.evaluate_citations \
  --input data/evaluation/claims_hybrid_claims_reviewer_answers.json
```

This checks exact cited document/page pairs against the pages retrieved for each answer. It catches citations that point to a page the search did not return, but it cannot tell whether the page logically supports the sentence; use RAGAS faithfulness and human source review for that.

Citation reports from all generated role sets:

| Role | Cited pages | Supported | Support precision | Report |
|---|---:|---:|---:|---|
| Reviewer | 45 | 45 | 100% | [JSON](../../data/evaluation/claims_citations_claims_reviewer.json) |
| Officer | 44 | 44 | 100% | [JSON](../../data/evaluation/claims_citations_claims_officer.json) |
| Customer | 51 | 51 | 100% | [JSON](../../data/evaluation/claims_citations_customer.json) |

Metrics:

- **Faithfulness** — answer statements supported by retrieved context.
- **Factual correctness** — answer compared with the benchmark’s expected facts.
- **Answer relevancy** — whether the answer addresses the question.
- **Context recall** — whether retrieved context covers expected facts.
- **Citation support precision** — a deterministic check in `evaluate_citations` that each parsed `[document, page]` citation exists in the passages returned for that answer. A missing citation scores zero; this check does not prove that the page semantically supports the sentence.

Restricted and unanswerable questions have no ground-truth answer facts, so they are excluded from these four averages and counted as skipped. Review their generated answers manually for correct abstention and non-disclosure. RAGAS is itself a model judge: scores are estimates, can vary, and do not replace checking citations against the original page or SME review.

The saved smoke-sample RAGAS reports use the first two answerable questions per role due to Gemini's free-tier request limit. They are deliberately marked as partial: reviewer 2/18, officer 2/17, customer 2/17 answerable questions were scored.

| Role | n | Faithfulness | Factual correctness | Answer relevancy | Context recall | Citation support precision | Report |
|---|---:|---:|---:|---:|---:|---:|---|
| Reviewer | 2/18 | 1.0000 | 0.5350 | 0.8353 | 1.0000 | 1.0000 | [JSON](../../data/evaluation/claims_ragas_claims_reviewer.json) |
| Officer | 2/17 | 1.0000 | 0.5150 | 0.8609 | 1.0000 | 1.0000 | [JSON](../../data/evaluation/claims_ragas_claims_officer.json) |
| Customer | 2/17 | 1.0000 | 0.5350 | 0.8347 | 1.0000 | 1.0000 | [JSON](../../data/evaluation/claims_ragas_customer.json) |

Generated 20-answer inputs are saved for [reviewer](../../data/evaluation/claims_hybrid_claims_reviewer_answers.json), [officer](../../data/evaluation/claims_hybrid_claims_officer_answers.json), and [customer](../../data/evaluation/claims_hybrid_customer_answers.json). Use the command above without `--limit` after quota allows for full RAGAS runs.

## Prompt and factual verification

The live chat instructions are in `backend/src/knowledge_hub/chat/chat_prompt.py`; the standalone RAG instructions are in `backend/src/knowledge_hub/retrieve/rag.py`. The chat agent appends citations for sources its tools used, but citation presence alone does not prove that every assertion is supported. For live-chat claims, retain question, tool results, response, citation links, and an SME label in a separate evaluation set before claiming a measured factual-correctness rate.
