"""Evaluate the retrieval layer against the golden set in data/evaluation/golden_set.json.

For each question, retrieves the top-k passages using hybrid search and checks
whether any of the expected sources appear among the retrieved chunks.
Saves a JSON report to data/evaluation/evaluation_report.json.
"""

import json
from pathlib import Path

from knowledge_hub.retrieve.retrieval import hybrid_search
from knowledge_hub.retrieve.metadata import metadata_search

GOLDEN_SET = Path("data") / "evaluation" / "golden_set.json"
REPORT_PATH = Path("data") / "evaluation" / "evaluation_report.json"
TOP_K = 5


def source_key(document) -> str:
    """Return a stable source identifier for a retrieved chunk."""
    meta = document.metadata
    source_id = meta.get("source_id") or meta.get("source", "unknown")
    return str(source_id)


def evaluate() -> dict:
    golden = json.loads(GOLDEN_SET.read_text(encoding="utf-8"))
    results = []
    total = len(golden)
    source_hits = 0

    for item in golden:
        question = item["question"]
        expected = set(item.get("expected_sources", []))

        # Retrieve top-k passages via hybrid search.
        retrieved = hybrid_search(question, limit=TOP_K)
        retrieved_sources = [source_key(d) for d in retrieved]

        # A hit means at least one expected source appears in retrieved sources.
        hit = bool(expected & set(retrieved_sources))
        if hit:
            source_hits += 1

        results.append({
            "question": question,
            "expected_sources": sorted(expected),
            "retrieved_sources": retrieved_sources,
            "hit": hit,
        })

    report = {
        "total_questions": total,
        "source_hits": source_hits,
        "source_hit_rate": round(source_hits / total, 3) if total else 0.0,
        "top_k": TOP_K,
        "results": results,
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    report = evaluate()
    print(json.dumps({
        "total_questions": report["total_questions"],
        "source_hits": report["source_hits"],
        "source_hit_rate": report["source_hit_rate"],
        "top_k": report["top_k"],
        "report_path": str(REPORT_PATH),
    }, indent=2))
