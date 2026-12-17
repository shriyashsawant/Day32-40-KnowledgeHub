# Evaluate the claims questions

Run from the repository root after setup. These commands use the [20 synthetic questions](../data/KnowledgeHub_Synthetic_Data_Pack/evaluation/rag_golden_questions.json), read the original PDFs and require no model.

```bash
.venv/bin/python -m backend.scripts.evaluate_claims
.venv/bin/python -m backend.scripts.evaluate_claims --role claims_officer
.venv/bin/python -m backend.scripts.evaluate_claims --role customer
```

A hit means at least one expected document visible to that role appeared among the first five returned passages. A question with multiple expected documents can pass with incomplete evidence. The live chat tool uses hybrid search. The default benchmark measures offline keyword search.

| Offline keyword run | Hits / eligible | Restricted | Unanswerable |
|---|---:|---:|---:|
| [Reviewer](../data/evaluation/claims_keyword_claims_reviewer.json) | 18 / 18 | 0 | 2 |
| [Officer](../data/evaluation/claims_keyword_claims_officer.json) | 17 / 17 | 1 | 2 |
| [Customer](../data/evaluation/claims_keyword_customer.json) | 17 / 17 | 1 | 2 |

Q18 needs historical material. Only the reviewer can see it. Q19 and Q20 have no supporting answer. These cases are listed separately. The benchmark fails if any restricted historical page reaches another role.

The reviewer initially missed Q18. Giving explicit document IDs priority fixed that miss. This small set guided the change, so use fresh questions to check performance on unseen phrasing.

## Optional Gemini checks

After configuring Gemini and ingesting the claims PDFs, run `python -m backend.scripts.evaluate_claims --mode hybrid` to evaluate the same indexed search used by the document tool. Query embeddings use the configured provider. Adding `--generate` sends the questions and retrieved evidence through the grounded answer chain for 20 generated answers. It does not test chat tool selection. The report is written under `data/evaluation/`, separately for each role, mode and generation option.

For each generated answer, compare the text with the expected facts and open the cited page. Record any unsupported assertion. Q19 and Q20 should acknowledge missing evidence. For restricted cases check that no historical details are disclosed. Report these checks separately from source hit rate.

The older `scripts.evaluate_golden` command covers mixed sample documents and the default collection. Keep its results separate.
