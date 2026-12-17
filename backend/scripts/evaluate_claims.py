"""Run the synthetic claims benchmark. Default keyword mode uses no model calls."""

import argparse
import json
from pathlib import Path

from knowledge_hub.claims import search_claim_documents, search_synthetic_pack
from knowledge_hub.data.claims_data import load_json

TOP_K = 5


def retrieve(question, role, mode):
    if mode == "keyword":
        return search_synthetic_pack(question, role=role, top_k=TOP_K)
    if mode == "hybrid":
        return search_claim_documents(question, role=role, top_k=TOP_K)
    raise ValueError("Choose keyword or hybrid retrieval")


def evaluate(role="claims_reviewer", mode="keyword", generate=False):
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
            row["answer"] = chain.invoke({"question": item["question"], "documents": documents})
            row["review"] = "check facts and citations" if expected else "check abstention"
        results.append(row)

    counts = {status: sum(r["status"] == status for r in results)
              for status in ("hit", "miss", "restricted", "unanswerable")}
    scored = counts["hit"] + counts["miss"]
    return {
        "role": role, "mode": mode, "generated": generate, "top_k": TOP_K,
        "questions": len(results), "scored": scored, **counts,
        "source_hit_rate": round(counts["hit"] / scored, 3) if scored else None,
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["keyword", "hybrid"], default="keyword")
    parser.add_argument("--role", choices=["customer", "claims_officer", "claims_reviewer"],
                        default="claims_reviewer")
    parser.add_argument("--generate", action="store_true", help="Generate 20 Gemini answers for SME review")
    args = parser.parse_args()
    report = evaluate(args.role, args.mode, args.generate)
    suffix = "_answers" if args.generate else ""
    path = Path("data/evaluation") / f"claims_{args.mode}_{args.role}{suffix}.json"
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(path, {key: value for key, value in report.items() if key != "results"})
