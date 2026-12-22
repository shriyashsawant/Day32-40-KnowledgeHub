# Explain KnowledgeHub in five minutes

Show page 3 of the [presentation](KnowledgeHub_Client_Overview.pdf). It links to the [architecture guide](ARCHITECTURE.md) and the [repository](https://github.com/shriyashsawant/Day32-40-KnowledgeHub). In a local checkout, open the [interactive explorer](architecture.html) and choose **Assessment**. Follow the three branches into validation. Point out that each retry goes back to just the affected check.

For a follow-up demo, use a customer claim. Have the reviewer request a garage name. In the customer overview, select the claim and send the name. The officer sees **Information received**, reads the timeline and confirms a new assessment. The reviewer can read the reply in the timeline. A text reply does not verify evidence or change the original estimate.

**Opening line** — “A claims officer needs to find the right policy wording, check a record and explain what still needs human attention. KnowledgeHub helps with those steps using fictional motor claims. A reviewer records the decision.”

## Minutes 1–2 · Start with a record

After installing the project, run these from the repository root. No key, server or vector index is needed. The script reads bundled JSON claims and policies, searches PDFs by keyword and prints a rule-based recommendation. It leaves the live SQLite database untouched and creates no review.

```bash
export PYTHONPATH="$PWD/backend/src${PYTHONPATH:+:$PYTHONPATH}"
.venv/bin/python -m backend.scripts.explain_claim CLM-1001
.venv/bin/python -m backend.scripts.explain_claim CLM-1003
.venv/bin/python -m backend.scripts.explain_claim CLM-1005
```

| Show | Explain | Ask the SME |
|---|---|---|
| CLM-1001, cracked windscreen | Rule OD-ACC-001 calls for review. The repair estimate is INR 7,050 parts + 1,500 labour + 1,539 tax = 10,089. | Which inspection or exclusion could change the outcome? |
| CLM-1003, dented rear door | The same rule applies. Missing close-up photos change the recommendation to request more information. | Should this evidence always be mandatory? |
| CLM-1005, outside policy period | PERIOD-001 returns `not_covered`. The script still calculates repair cost. The live workflow would send the report to a reviewer. | Should the UI hide the estimate in this case? |

Point to the two amounts for CLM-1001 if asked. The sample claim contains a reported estimate of INR 12,000. The rate card independently calculates INR 10,089. Neither amount authorizes a payment.

## Minutes 3–4 · Show where GenAI helps

For live chat follow the [setup](../README.md#run-locally), sign in as the claims officer and use a fresh session. These are expected paths. Model tool choices can vary.

1. Ask **“What photographs should be collected for accident damage?”** Look for SOP-002. Open the [source PDF](../data/KnowledgeHub_Synthetic_Data_Pack/rag_documents/sops/SOP-002_accident_evidence_and_photograph_requirements.pdf) and check each factual claim. Retrieval-augmented generation (RAG) means finding relevant passages and giving them to the model to write an answer.
2. Ask **“Check coverage for CLM-1005. Which rule applies?”** Expect PERIOD-001. Python compares the incident date with policy dates. The model explains the result. A general policy passage alone cannot establish the dates for this claim.
3. Ask **“Check coverage for CLM-9999.”** With the original sample data, expect a missing record. Treat invented details as a failed test. If a live call fails, show the offline example and label it clearly.

## Minute 5 · Explain control and ownership

- **Chat** sends every question to Gemini. Ask “How much might it cost to fix CLM-1001?” Gemini can request the estimate tool. Python calculates the amount and Gemini explains it. Open the sources and verify the rate card.
- **Assessment on page 6** runs three Python checks in parallel. Policy checks dates and exclusions, evidence finds local PDF pages and the estimate uses the rate card. A timeout can trigger up to two retries of just that check.
- **Suggested action on page 7** comes from Python during report preparation. When available, Gemini compares the incident with the linked policy pages. A conflict calls for resolving the discrepancy. An unclear comparison calls for checking the full wording. Evidence requests, incomplete checks and exclusions take priority. The coverage result stays unchanged.
- **Human review on page 8** pauses the graph in SQLite. The reviewer records a decision and a reason. FastAPI resumes the saved execution and the graph writes the decision to the audit ledger. Open **History** to show the reason.
- **Scope** is local training. Sign in as `officer/officer` or `reviewer/reviewer`; JWTs protect the API routes. The customer profile remains a demo selector. Use fictional data only.
- **Customer intake** uses explicit sample links: each selectable demo profile sees only its mapped policies, and the selected policy supplies the vehicle type. The backend checks the same mapping when a request is submitted. These fixtures make the demo flow consistent; they do not verify real customer identity or vehicle ownership.

## Intermediate walkthrough · Where to make a change

| Change | Start here | Prove it worked |
|---|---|---|
| Policy wording or procedure | Update the synthetic PDF, matching text and manifest as needed. Rebuild with `python -m backend.scripts.ingest_claims_pack`. | Ask the photo question and inspect the returned page. |
| Coverage condition | Edit `lookup_policy_coverage` in [claims_service.py](../backend/src/knowledge_hub/claims/claims_service.py). JSON supplies rule reasons, Python chooses the rule. | Test the last active date and the following day in `tests/test_claims_service.py`. |
| Repair price | Change a value in [rate_card.json](../data/KnowledgeHub_Synthetic_Data_Pack/structured_data/rate_card.json). | Recalculate parts, labour and tax by hand. Compare the demo and update expected amounts only after verification. |
| Required evidence | Review `route_claim` and `apply_review_guidance` in [assessment_nodes.py](../backend/src/knowledge_hub/claims/assessment_nodes.py) and the checklist in [intake_rules.py](../backend/src/knowledge_hub/data/intake_rules.py). | Compare CLM-1001 and CLM-1003, then run the scenario tests. |
| Tool choice or wording | Read the [prompt](../backend/src/knowledge_hub/chat/chat_prompt.py), [tool descriptions](../backend/src/knowledge_hub/chat/chat_tools.py) and [graph](../backend/src/knowledge_hub/chat/chat_graph.py). | Compare a greeting with a claim-specific question. |
| Search ranking | Inspect [hybrid_search.py](../backend/src/knowledge_hub/retrieve/hybrid_search.py). Chroma matches meaning, BM25 matches words, and reciprocal rank fusion combines the two rankings. | Compare the same questions and roles before and after. Check historical claims remain reviewer-only. |

**Worked change exercise.** In a local copy, change only the severity of CLM-1001 from minor to moderate. Predict which fields will change. Rerun the demo. The rate multiplier changes, while policy dates, coverage rule and evidence stay the same. Restore the original value before running the suite. Structured data changes need no PDF rebuild.

## Show the engineering checks

- Open the [page modules](../frontend/ui/). The entry point handles navigation. Review submits both preparation and decision through FastAPI. The ledger accepts one decision per review.
- Ask two document questions. Inspect the source panel and verify the page numbers against the PDFs. Sources refer to individual pages or record keys, including the shared SQLite file for registered claims.
- Run the [claims evaluation](evaluation.md). Explain why finding an expected source and writing a correct answer are different checks.
- Run `.venv/bin/python -m pytest -q` for regressions. Automated tests use local data and model doubles. Live answer quality still requires SME review.
