# Evaluate the claims questions

Run from the repository root after setup. These commands use the [20 synthetic questions](../data/KnowledgeHub_Synthetic_Data_Pack/evaluation/rag_golden_questions.json), read the original PDFs and require no model.

```bash
export PYTHONPATH="$PWD/backend/src${PYTHONPATH:+:$PYTHONPATH}"
.venv/bin/python -m backend.scripts.evaluate_claims
.venv/bin/python -m backend.scripts.evaluate_claims --role claims_officer
.venv/bin/python -m backend.scripts.evaluate_claims --role customer
```

A hit means at least one expected source document visible to that role appears in the top five results. Results are deduplicated by document ID for ranking metrics. Scores are macro-averaged across answerable questions visible to the selected role; restricted and unanswerable questions are counted separately and excluded from the averages.

| Offline keyword run | Hit rate@5 | Precision@5 | Recall@5 | F1@5 | MRR | MAP@5 | nDCG@5 | Restricted | Unanswerable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [Reviewer](../data/evaluation/claims_keyword_claims_reviewer.json) | 100.0% | 22.2% | 91.7% | 35.2% | 86.3% | 82.0% | 85.7% | 0 | 2 |
| [Officer](../data/evaluation/claims_keyword_claims_officer.json) | 94.1% | 22.4% | 91.2% | 35.3% | 86.8% | 84.3% | 86.7% | 1 | 2 |
| [Customer](../data/evaluation/claims_keyword_customer.json) | 94.1% | 22.4% | 91.2% | 35.3% | 86.8% | 84.3% | 86.7% | 1 | 2 |

**Metric meanings:** Precision@5 is the share of five result slots containing an expected source; Recall@5 is the share of expected sources retrieved; F1@5 balances precision and recall. MRR rewards a relevant source appearing early, MAP@5 averages precision at each relevant rank, and nDCG@5 rewards relevant sources near the top while accounting for multiple expected sources. Hit rate@5 is the source-hit rate.

These snapshots measure keyword retrieval only. Run `--mode hybrid` for the indexed hybrid retriever. Retrieval scores do not show whether Gemini's answer is factually correct; generated answers need a separate human review.

Q12 missed POL-001 in the first five results for officers and customers. This question asks whether an old claim can determine coverage for a new claim.

Q18 needs historical material. Only the reviewer can see it. Q19 and Q20 have no supporting answer. These cases are listed separately. The benchmark fails if any restricted historical page reaches another role.

The reviewer initially missed Q18. Giving explicit document IDs priority fixed that miss. This small set guided the change, so use fresh questions to check performance on unseen phrasing.

## Optional Gemini checks

After configuring Gemini and ingesting the claims PDFs, run `python -m backend.scripts.evaluate_claims --mode hybrid` to evaluate the same indexed search used by the document tool. Query embeddings use the configured provider. Adding `--generate` sends the questions and retrieved evidence through the grounded answer chain for 20 generated answers. It does not test chat tool selection. The report is written under `data/evaluation/`, separately for each role, mode and generation option.

For each generated answer, compare the text with the expected facts and open the cited page. Record any unsupported assertion. Q19 and Q20 should acknowledge missing evidence. For restricted cases check that no historical details are disclosed. Report these checks separately from source hit rate.
