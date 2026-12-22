import argparse
import json
from pathlib import Path

from backend.scripts.evaluate_ragas import check_citations


def evaluate_report(report: dict) -> dict:
    """Measure whether cited document/page pairs were actually retrieved."""
    if report.get("generated") is not True:
        raise ValueError("Input must come from evaluate_claims --generate.")
    role = report.get("role")
    if role not in {"customer", "claims_officer", "claims_reviewer"}:
        raise ValueError("Unsupported role in evaluation report.")

    results = []
    total_citations = supported_citations = 0
    for row in report.get("results", []):
        if role != "claims_reviewer" and any(
            source.startswith("HIST-") for source in row.get("retrieved_sources", [])
        ):
            raise PermissionError(f"Restricted historical source in {row.get('id', 'unknown')}")
        grounding = check_citations(row.get("answer", ""), row.get("retrieved_citations", []))
        total_citations += grounding["citation_count"]
        supported_citations += grounding["supported_citations"]
        results.append({"id": row.get("id"), "question": row.get("question"), **grounding})

    return {
        "role": role,
        "answers": len(results),
        "citation_count": total_citations,
        "supported_citations": supported_citations,
        "citation_support_precision": (
            round(supported_citations / total_citations, 4) if total_citations else 0.0
        ),
        "definition": "A citation is supported when its exact document ID and page appear in that answer's retrieved passages.",
        "results": results,
    }


def main() -> None:
    """Check saved answers against their retrieved pages and write the citation report."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument(
        "--input", type=Path,
        default=Path("data/evaluation/claims_hybrid_claims_reviewer_answers.json"),
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = evaluate_report(json.loads(args.input.read_text(encoding="utf-8")))
    output = args.output or Path("data/evaluation") / f"claims_citations_{report['role']}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "results"}, indent=2))


if __name__ == "__main__":
    main()
