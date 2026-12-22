"""Score saved grounded answers with RAGAS; evaluator calls require Google credentials."""

import argparse
import json
import math
import os
import re
from importlib.metadata import version
from pathlib import Path
from statistics import mean
from typing import Any

ROLES = {"customer", "claims_officer", "claims_reviewer"}
METRICS = ("faithfulness", "factual_correctness", "answer_relevancy", "context_recall")
METRIC_COLUMNS = {
    "factual_correctness": ("factual_correctness", "factual_correctness(mode=f1)"),
}
CITATION_PATTERN = re.compile(r"\[\s*([A-Z][A-Z0-9_-]*)\s*,\s*(?:page\s*)?(\d+)\s*\]", re.I)


def load_generation_samples(
    report: dict[str, Any], limit: int | None = None
) -> tuple[list[dict], int, int]:
    """Prepare grounded, answerable rows and count abstention/restricted rows separately."""
    if report.get("generated") is not True:
        raise ValueError("Input must come from evaluate_claims --generate.")
    role = report.get("role")
    if role not in ROLES:
        raise ValueError(f"Unsupported role in evaluation report: {role}")

    rows = report.get("results", [])
    if role != "claims_reviewer":
        for row in rows:
            if any(source.startswith("HIST-") for source in row.get("retrieved_sources", [])):
                raise PermissionError(f"Restricted historical source in {row.get('id', 'unknown')}")

    valid = [row for row in rows if row.get("expected_facts") and row.get("answer")]
    skipped = len(rows) - len(valid)
    eligible = len(valid)
    if limit is not None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        valid = valid[:limit]
    if not valid:
        raise ValueError("No answerable generated examples with reference facts were found.")
    not_run = eligible - len(valid)

    samples = []
    for row in valid:
        contexts = row.get("retrieved_contexts")
        citations = row.get("retrieved_citations")
        if contexts is None or citations is None:
            raise ValueError(
                "Generated answers do not include contexts and page IDs. Rerun evaluate_claims --generate."
            )
        reference = row.get("reference") or "; ".join(row["expected_facts"])
        samples.append({
            "user_input": row["question"],
            "retrieved_contexts": contexts,
            "retrieved_citations": citations,
            "response": row["answer"],
            "reference": reference,
            "id": row.get("id", f"Q{len(samples) + 1:02d}"),
        })
    return samples, skipped, not_run


def check_citations(answer: str, retrieved_citations: list[dict]) -> dict[str, Any]:
    """Check whether cited document/page pairs exist among the retrieved passages."""
    cited = [(source.upper(), page) for source, page in CITATION_PATTERN.findall(answer)]
    available = {
        (str(item.get("source", item.get("document_id", ""))),
         str(item.get("page", item.get("section", ""))))
        for item in retrieved_citations
    }
    supported = [pair for pair in cited if pair in available]
    return {
        "citation_count": len(cited),
        "supported_citations": len(supported),
        "citation_support_precision": round(len(supported) / len(cited), 4) if cited else 0.0,
        "cited_pages": [{"source": source, "page": page, "supported": (source, page) in available}
                        for source, page in cited],
    }


def score_samples(samples: list[dict]) -> list[dict]:
    """Use Gemini as RAGAS judge; use the configured embedding model for relevance."""
    from knowledge_hub.config.settings import CHAT_MODEL, EMBEDDING_MODEL

    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("Set GOOGLE_API_KEY before running RAGAS generation evaluation.")

    from ragas import EvaluationDataset, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import AnswerRelevancy, Faithfulness, FactualCorrectness, LLMContextRecall
    from ragas.run_config import RunConfig
    from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

    llm = LangchainLLMWrapper(ChatGoogleGenerativeAI(model=CHAT_MODEL, temperature=0))
    embeddings = LangchainEmbeddingsWrapper(GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL))
    metrics = [
        Faithfulness(llm=llm),
        FactualCorrectness(llm=llm),
        # Gemini's configured flash-lite model supports one structured candidate per call.
        AnswerRelevancy(llm=llm, embeddings=embeddings, strictness=1),
        LLMContextRecall(llm=llm),
    ]
    dataset = EvaluationDataset.from_list([
        {key: row[key] for key in ("user_input", "retrieved_contexts", "response", "reference")}
        for row in samples
    ])
    result = evaluate(
        dataset=dataset,
        metrics=metrics,
        llm=llm,
        embeddings=embeddings,
        run_config=RunConfig(max_workers=1, max_retries=2, max_wait=45),
        raise_exceptions=False,
        show_progress=False,
    )
    frame = result.to_pandas()
    scored = []
    for index, sample in enumerate(samples):
        scores = {}
        for metric in METRICS:
            column = next(
                (name for name in METRIC_COLUMNS.get(metric, (metric,)) if name in frame),
                None,
            )
            value = frame.iloc[index][column] if column else None
            try:
                score = float(value) if value is not None else None
            except (TypeError, ValueError):
                score = None
            scores[metric] = None if score is None or math.isnan(score) else score
        scored.append({
            "id": sample["id"],
            "question": sample["user_input"],
            "scores": scores,
            "citation_grounding": check_citations(
                sample["response"], sample["retrieved_citations"]
            ),
        })
    return scored


def summarize(scored: list[dict]) -> dict[str, float | None]:
    """Macro-average each available RAGAS metric across the scored answers."""
    summary = {}
    for metric in METRICS:
        values = [row["scores"][metric] for row in scored if row["scores"][metric] is not None]
        summary[metric] = round(mean(values), 4) if values else None
    citation_count = sum(row["citation_grounding"]["citation_count"] for row in scored)
    supported = sum(row["citation_grounding"]["supported_citations"] for row in scored)
    summary["citation_support_precision"] = round(supported / citation_count, 4) if citation_count else 0.0
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", type=Path,
        default=Path("data/evaluation/claims_hybrid_claims_reviewer_answers.json"),
        help="Generated report from evaluate_claims --mode hybrid --generate",
    )
    parser.add_argument("--output", type=Path, help="Where to save the RAGAS report")
    parser.add_argument("--limit", type=int, help="Score only the first N eligible questions")
    args = parser.parse_args()

    report = json.loads(args.input.read_text(encoding="utf-8"))
    samples, skipped, not_run = load_generation_samples(report, args.limit)
    scored = score_samples(samples)
    from knowledge_hub.config.settings import CHAT_MODEL, EMBEDDING_MODEL

    result = {
        "role": report["role"],
        "input": str(args.input),
        "ragas_version": version("ragas"),
        "judge_model": CHAT_MODEL,
        "embedding_model": EMBEDDING_MODEL,
        "metrics": summarize(scored),
        "evaluated": len(scored),
        "skipped_without_reference": skipped,
        "eligible_not_run_due_to_limit": not_run,
        "results": scored,
        "limits": "RAGAS scores are judge-model estimates, not proof of factual correctness. Review cited pages manually.",
    }
    output = args.output or Path("data/evaluation") / f"claims_ragas_{report['role']}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "results"}, indent=2))


if __name__ == "__main__":
    main()
