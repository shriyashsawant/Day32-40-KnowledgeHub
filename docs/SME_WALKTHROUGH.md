# Explain KnowledgeHub in five minutes

**Opening line** — “A claims officer needs to find the right policy wording, check a record and explain what still needs human attention. KnowledgeHub helps with those steps using fictional motor claims. A reviewer records the decision.”

## Minutes 1–2 · Start with a record

After installing the project, run these from the repository root. No key, server or vector index is needed. The script reads sample JSON and searches PDFs by keyword. It creates no review and calls no model.

```bash
.venv/bin/python -m scripts.explain_claim CLM-1001
.venv/bin/python -m scripts.explain_claim CLM-1003
.venv/bin/python -m scripts.explain_claim CLM-1005
```

| Show | Explain | Ask the SME |
|---|---|---|
| CLM-1001, cracked windscreen | Rule OD-ACC-001 calls for review. The repair estimate is INR 7,050 parts + 1,500 labour + 1,539 tax = 10,089. | Which inspection or exclusion could change the outcome? |
| CLM-1003, dented rear door | The same rule applies. Missing close-up photos change the recommendation to request more information. | Should this evidence always be mandatory? |
| CLM-1005, outside policy period | PERIOD-001 returns `not_covered`. The system still calculates repair cost and sends the case to a human. | Should the UI hide the estimate in this case? |

Point to the two amounts for CLM-1001 if asked. The JSON record contains a reported estimate of INR 12,000. The rate card independently calculates INR 10,089. Neither amount authorizes a payment.

## Minutes 3–4 · Show where GenAI helps

For live chat follow the [setup](../README.md#run-locally), select Claims Officer and use a fresh session. These are expected paths. Model tool choices can vary.

1. Ask **“What photographs should be collected for accident damage?”** Look for SOP-002. Open the [source text](../data/KnowledgeHub_Synthetic_Data_Pack/rag_documents/sops/SOP-002_accident_evidence_and_photograph_requirements.txt) and check each factual claim. Retrieval-augmented generation (RAG) means finding relevant passages and giving them to the model to write an answer.
2. Ask **“Check coverage for CLM-1005. Which rule applies?”** Expect PERIOD-001. Python compares the incident date with policy dates. The model explains the result. A general policy passage alone cannot establish the dates for this claim.
3. Ask **“Check coverage for CLM-9999.”** With the original sample data, expect a missing record. Treat invented details as a failed test. If a live call fails, show the offline example and label it clearly.

## Minute 5 · Explain control and ownership

- **Chat** first checks explicit local commands. Try `coverage CLM-1005` or `search accident photographs` and show the zero-call label. For open-ended questions, chat follows a loop. Streamlit sends a question to FastAPI. Gemini can request document search, claim lookup, policy lookup, coverage or repair estimation. Python runs the requested tool and sends the result back. The model writes the response. The app collects source references from tool results. A reference alone does not prove the answer follows from the evidence.
- **Assessment** follows a fixed sequence. Load claim → check policy → retrieve evidence → calculate cost → assemble report → pause. A reviewer can approve the recommendation, override it or request information. LangGraph saves progress so the review can resume. The report summary comes from the claim description. Retrieved pages supply references. The routing function reads coverage and missing evidence.
- **Scope** is local training. The role selector simulates identity. The API has no authentication. Use fictional data only.

## Intermediate walkthrough · Where to make a change

| Change | Start here | Prove it worked |
|---|---|---|
| Policy wording or procedure | Update the synthetic PDF, matching text and manifest as needed. Rebuild with `python -m scripts.ingest_claims_pack`. | Ask the photo question and inspect the returned page. |
| Coverage condition | Edit `lookup_policy_coverage` in [claims_service.py](../src/knowledge_hub/claims/claims_service.py). JSON supplies rule reasons, Python chooses the rule. | Test the last active date and the following day in `tests/test_claims_service.py`. |
| Repair price | Change a value in [rate_card.json](../data/KnowledgeHub_Synthetic_Data_Pack/structured_data/rate_card.json). | Recalculate parts, labour and tax by hand. Compare the demo and update expected amounts only after verification. |
| Required evidence | Review `route_claim` in [assessment.py](../src/knowledge_hub/claims/assessment.py) and intake options in `data/claim_intake.py` under the package. | Compare CLM-1001 and CLM-1003, then run the scenario tests. |
| Tool choice or wording | Check `direct_answer` in [direct.py](../src/knowledge_hub/api/direct.py) first. Then trace `answer_chat`, `_build_chat_graph` and `_build_tools` in [chat.py](../src/knowledge_hub/api/chat.py). | Test a general question and an ID-specific question in `tests/test_chat_graph.py`, then check live responses separately. |
| Search ranking | Inspect [retrieval.py](../src/knowledge_hub/retrieve/retrieval.py). Vector search finds similar meanings. BM25 ranks matching words. Reciprocal rank fusion rewards passages that rank highly in either list. | Compare the same questions and roles before and after. Check historical claims remain reviewer-only. |

**Worked change exercise.** In a local copy, change only the severity of CLM-1001 from minor to moderate. Predict which fields will change. Rerun the demo. The rate multiplier changes, while policy dates, coverage rule and evidence stay the same. Restore the original value before running the suite. Structured data changes need no PDF rebuild.

## Project review · What to simplify next

1. **Use one claims path for teaching.** Follow [explain_claim.py](../scripts/explain_claim.py), then chat, then assessment. Leave generic sample documents, standalone RAG examples, rolling summaries and checkpoint internals for later. The live claims ingestion script uses 700-character chunks with 100 overlap and the dedicated `knowledgehub_claims` collection.
2. **Make evaluation claims-specific.** The existing `scripts/evaluate_golden.py` checks whether any expected source appears in the top five on the default collection. Its mixed sample score cannot measure claims answer accuracy. Use the [20 claims questions](../data/KnowledgeHub_Synthetic_Data_Pack/evaluation/rag_golden_questions.json) with role-aware search. Score source hits separately from factual answers. Review Q19 and Q20 separately because they have no expected sources. Test reviewer-only history with both permitted and restricted roles.
3. **Keep one implementation of review actions.** [Streamlit](../scripts/streamlit_app.py) calls the chat API but also accesses storage and assessment code directly. Move shared start/resume logic into one service used by the UI and API. Check that the same execution yields one recorded decision and audit history from either entry point.
4. **Improve source tracing.** In chat, repeated document or claim searches overwrite earlier results. Coverage citations also label registered claims as JSON. Preserve all calls and derive each label from the record origin. Test two searches in one turn and one SQLite-backed claim.
5. **Before any real deployment**, verify identity server-side, bind sessions and records to that identity and enforce access on every request. Keep this outside the beginner demo.

Run `.venv/bin/python -m pytest -q` for regression checks. A passing mocked chat test verifies orchestration. Live model quality still needs separate review.
