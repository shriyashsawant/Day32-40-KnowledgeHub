import json

from backend.scripts.evaluate_finops import evaluate_finops


def test_finops_reports_missing_usage_without_faking_cost(tmp_path):
    (tmp_path / "claims_hybrid_customer_answers.json").write_text(
        json.dumps({"generated": True, "results": [{"answer": "sample"}]}),
        encoding="utf-8",
    )
    (tmp_path / "claims_ragas_customer.json").write_text(
        json.dumps({"metrics": {"faithfulness": 0.9}}),
        encoding="utf-8",
    )

    report = evaluate_finops(tmp_path)

    assert report["status"] == "not_instrumented"
    assert report["usage_metadata_coverage"] == 0.0
    assert report["estimated_cost"] is None
