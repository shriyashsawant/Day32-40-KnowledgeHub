import argparse
import json
import math
from pathlib import Path
import time

from knowledge_hub.claims import search_claim_documents, search_synthetic_pack
from knowledge_hub.data.claims_data import load_json

TOP_K = 5


def ranking_metrics(expected_sources, retrieved_sources, k=TOP_K):
    """Score distinct source documents in rank order for one question."""
    relevant = set(expected_sources)
    ranked = list(dict.fromkeys(retrieved_sources))[:k]
    relevance = [source in relevant for source in ranked]
    hits = sum(relevance)
    precision = hits / k if k else 0.0
    recall = hits / len(relevant) if relevant else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    ranks = [rank for rank, is_relevant in enumerate(relevance, start=1) if is_relevant]
    reciprocal_rank = 1 / ranks[0] if ranks else 0.0
    average_precision = (
        sum(index / rank for index, rank in enumerate(ranks, start=1))
        / min(len(relevant), k)
        if relevant and k
        else 0.0
    )
    dcg = sum(1 / math.log2(rank + 1) for rank in ranks)
    ideal_dcg = sum(
        1 / math.log2(rank + 1) for rank in range(1, min(len(relevant), k) + 1)
    )
    ndcg = dcg / ideal_dcg if ideal_dcg else 0.0
    return {
        f"precision_at_{k}": precision,
        f"recall_at_{k}": recall,
        f"f1_at_{k}": f1,
        "reciprocal_rank": reciprocal_rank,
        f"average_precision_at_{k}": average_precision,
        f"ndcg_at_{k}": ndcg,
    }


def retrieve(question, role, mode):
    """Retrieve benchmark evidence with the selected search mode and role."""
    if mode == "keyword":
        return search_synthetic_pack(question, role=role, top_k=TOP_K)
    if mode in {"dense", "hybrid"}:
        return search_claim_documents(question, role=role, top_k=TOP_K, retrieval_mode=mode)
    raise ValueError("Choose keyword, dense or hybrid retrieval")


def evaluate(role="claims_reviewer", mode="keyword", generate=False, delay=0.0):
    """Measure role-scoped retrieval and optionally generate answers for the benchmark."""
    questions = load_json("evaluation/rag_golden_questions.json")
    results = []
    if generate:
        from knowledge_hub.retrieve.rag import build_rag_chain
        from langchain_core.documents import Document
        chain = build_rag_chain()

    for item in questions:
        pages = retrieve(item["question"], role, mode)
        ids = [page["document_id"] for page in pages]
        if role != "claims_reviewer" and any(doc.startswith("HIST-") for doc in ids):
            raise PermissionError(f"Restricted evidence returned for {item['id']}")
        expected = [doc for doc in item["expected_sources"]
                    if role == "claims_reviewer" or not doc.startswith("HIST-")]
        if item.get("unanswerable"):
            status = "unanswerable"
        elif not expected:
            status = "restricted"
        else:
            status = "hit" if set(expected).intersection(ids) else "miss"
        row = {
            "id": item["id"], "question": item["question"], "status": status,
            "expected_sources": expected, "retrieved_sources": ids,
            "expected_facts": item["answer_facts"] if expected else [],
        }
        if generate:
            documents = [Document(page_content=p["text"], metadata={
                "source_id": p["document_id"], "page_number": p["section"],
            }) for p in pages]
            if delay > 0:
                time.sleep(delay)
            row["answer"] = chain.invoke({"question": item["question"], "documents": documents})
            row["retrieved_contexts"] = [page["text"] for page in pages]
            row["retrieved_citations"] = [
                {"source": page["document_id"], "page": page["section"]}
                for page in pages
            ]
            row["reference"] = "; ".join(row["expected_facts"])
            row["review"] = "check facts and citations" if expected else "check abstention"
        results.append(row)

    counts = {status: sum(r["status"] == status for r in results)
              for status in ("hit", "miss", "restricted", "unanswerable")}
    scored_results = [row for row in results if row["status"] in {"hit", "miss"}]
    scored = len(scored_results)
    per_question_metrics = [
        ranking_metrics(row["expected_sources"], row["retrieved_sources"])
        for row in scored_results
    ]
    metric_names = ranking_metrics([], []).keys()
    metrics = {
        name: round(
            sum(row[name] for row in per_question_metrics) / scored,
            3,
        ) if scored else None
        for name in metric_names
    }
    metrics["mrr"] = metrics.pop("reciprocal_rank")
    metrics["map_at_5"] = metrics.pop("average_precision_at_5")
    metrics["hit_rate_at_5"] = round(counts["hit"] / scored, 3) if scored else None
    return {
        "role": role, "mode": mode, "generated": generate, "top_k": TOP_K,
        "questions": len(results), "scored": scored, **counts,
        "source_hit_rate": round(counts["hit"] / scored, 3) if scored else None,
        "metrics": metrics,
        "metrics_scope": "Macro average over answerable, role-visible questions; restricted and unanswerable questions are excluded.",
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the synthetic claims benchmark. Default keyword mode uses no model calls.")
    parser.add_argument("--mode", choices=["keyword", "dense", "hybrid"], default="keyword")
    parser.add_argument("--role", choices=["customer", "claims_officer", "claims_reviewer"],
                        default="claims_reviewer")
    parser.add_argument("--generate", action="store_true", help="Generate 20 Gemini answers for SME review")
    parser.add_argument("--delay", type=float, default=0.0,
                        help="Seconds to pause before each generated answer (use about 4.2 for a 15 RPM limit)")
    args = parser.parse_args()
    if args.delay < 0:
        parser.error("--delay must be zero or greater")
    report = evaluate(args.role, args.mode, args.generate, args.delay)
    suffix = "_answers" if args.generate else ""
    path = Path("data/evaluation") / f"claims_{args.mode}_{args.role}{suffix}.json"
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(path, {key: value for key, value in report.items() if key != "results"})
