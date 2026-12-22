"""Check whether saved generation/evaluation reports contain usage or cost data."""

import argparse
import json
from pathlib import Path


def contains_usage(report: dict) -> bool:
    """Look for the small set of usage fields expected in an instrumented report."""
    usage_keys = {"usage", "usage_metadata", "token_usage", "cost_usd"}
    if usage_keys.intersection(report):
        return True
    return any(
        isinstance(row, dict) and usage_keys.intersection(row)
        for row in report.get("results", [])
    )


def evaluate_finops(folder: Path) -> dict:
    """Report telemetry coverage without inventing token or dollar estimates."""
    generation_reports = sorted(folder.glob("claims_hybrid_*_answers.json"))
    ragas_reports = sorted(folder.glob("claims_ragas_*.json"))
    reports = generation_reports + ragas_reports
    metered = sum(contains_usage(json.loads(path.read_text(encoding="utf-8"))) for path in reports)
    return {
        "status": "metered" if reports and metered == len(reports) else "not_instrumented",
        "generation_reports_checked": len(generation_reports),
        "ragas_reports_checked": len(ragas_reports),
        "reports_with_usage_or_cost_fields": metered,
        "usage_metadata_coverage": round(metered / len(reports), 4) if reports else None,
        "estimated_cost": None,
        "message": "Provider token usage and price rates are not captured; no cost estimate is available.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path("data/evaluation"))
    parser.add_argument("--output", type=Path, default=Path("data/evaluation/finops_latest.json"))
    args = parser.parse_args()
    result = evaluate_finops(args.folder)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
