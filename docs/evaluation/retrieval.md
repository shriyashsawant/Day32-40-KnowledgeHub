# Retrieval evaluation

## What it measures

The 20-question benchmark measures whether the expected source document appears in the top five results. It reports hit rate, precision, recall, F1, MRR, MAP, and nDCG. Results are deduplicated by document ID before ranking metrics are calculated.

It also checks role boundaries: customers and officers must not retrieve historical-claim documents; reviewers may. Search now applies both permitted `source_type` and manifest `access_level` before dense/BM25 ranking, then checks the returned metadata again.

## Run the offline keyword baseline

No API key or Chroma index is needed:

```bash
.venv/bin/python -m backend.scripts.evaluate_claims --mode keyword --role customer
.venv/bin/python -m backend.scripts.evaluate_claims --mode keyword --role claims_officer
.venv/bin/python -m backend.scripts.evaluate_claims --mode keyword --role claims_reviewer
```

## Compare dense and hybrid retrieval

Build or refresh the claims index first, then evaluate the same Chroma + BM25 search used by chat:

```bash
.venv/bin/python -m backend.scripts.ingest_claims_pack
.venv/bin/python -m backend.scripts.evaluate_claims --mode dense --role claims_officer
.venv/bin/python -m backend.scripts.evaluate_claims --mode hybrid --role claims_officer
```

Dense mode uses Chroma vector similarity only. Hybrid mode combines dense similarity with BM25 using reciprocal-rank fusion. Indexing and both indexed modes require the configured Gemini embedding key. Each report is written under `data/evaluation/` with its mode and role in the filename.

## Reading results

Precision@5 is the fraction of the five slots containing an expected source. Recall@5 is the fraction of expected sources found. MRR rewards a relevant document appearing earlier; MAP and nDCG account for rank and multiple relevant documents. Restricted and unanswerable cases are counted separately, not blended into answerable-question averages.

Existing keyword snapshots:

| Role | Hit rate@5 | Precision@5 | Recall@5 | F1@5 | MRR | MAP@5 | nDCG@5 | Restricted | Unanswerable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [Reviewer](../../data/evaluation/claims_keyword_claims_reviewer.json) | 100.0% | 22.2% | 91.7% | 35.2% | 86.3% | 82.0% | 85.7% | 0 | 2 |
| [Officer](../../data/evaluation/claims_keyword_claims_officer.json) | 94.1% | 22.4% | 91.2% | 35.3% | 86.8% | 84.3% | 86.7% | 1 | 2 |
| [Customer](../../data/evaluation/claims_keyword_customer.json) | 94.1% | 22.4% | 91.2% | 35.3% | 86.8% | 84.3% | 86.7% | 1 | 2 |

The role-specific runs now include dense-only and hybrid results too:

| Mode | Role | Hit@5 | Precision@5 | Recall@5 | MRR | nDCG@5 | Saved report |
|---|---|---:|---:|---:|---:|---:|---|
| Dense | Customer | 100.0% | 24.7% | 100.0% | 89.7% | 92.0% | [JSON](../../data/evaluation/claims_dense_customer.json) |
| Dense | Officer | 100.0% | 24.7% | 100.0% | 89.7% | 92.0% | [JSON](../../data/evaluation/claims_dense_claims_officer.json) |
| Dense | Reviewer | 100.0% | 24.4% | 97.2% | 88.0% | 89.8% | [JSON](../../data/evaluation/claims_dense_claims_reviewer.json) |
| Hybrid | Customer | 94.1% | 22.4% | 91.2% | 90.2% | 89.3% | [JSON](../../data/evaluation/claims_hybrid_customer.json) |
| Hybrid | Officer | 94.1% | 22.4% | 91.2% | 90.2% | 89.3% | [JSON](../../data/evaluation/claims_hybrid_claims_officer.json) |
| Hybrid | Reviewer | 100.0% | 22.2% | 91.7% | 90.7% | 88.9% | [JSON](../../data/evaluation/claims_hybrid_claims_reviewer.json) |

These are keyword-only snapshots. The small fixed set may have guided earlier retrieval changes, so check new questions with unseen wording before accepting a ranking improvement.
