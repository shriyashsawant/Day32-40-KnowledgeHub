"""Run the project phase offline evaluation scorecards over the synthetic project."""

# Import asynchronous helpers for the transient-failure scorecard.
import asyncio
# Parse baseline comparison and update options.
import argparse
# Import JSON to read the corpus labels and save a baseline report.
import json
# Import temporary directories to isolate reviewer audit test data.
import tempfile
# Import timestamps for reproducible report provenance.
from datetime import datetime, timezone
# Use project paths independent of the current shell directory.
from pathlib import Path
# Import deterministic service functions used in the tool scorecard.
from knowledge_hub.claims_data import get_claim, load_json
from knowledge_hub.claims_service import get_claim_details, lookup_policy_coverage, search_synthetic_pack
# Import the simple project phase estimate and route functions.
from knowledge_hub.assessment import calculate_estimate, route_claim
# Import retry, idempotency, fallback and review functions.
from knowledge_hub import reliability

# Resolve the top-level project folder from the evaluation script path.
PROJECT = Path(__file__).resolve().parents[1]
# Point to the included cleaned fictional data pack.
PACK = PROJECT / "data" / "KnowledgeHub_Synthetic_Data_Pack"
# Point to the requested baseline artifact location.
REPORT_PATH = PROJECT / "docs" / "reports" / "release_baseline.json"


# Score the 20 labelled questions using direct local PDF passage retrieval.
def evaluate_retrieval() -> dict:
    # Load the pack's documented 20-question golden set.
    questions = load_json("evaluation/rag_golden_questions.json")
    # Read only document IDs from the source inventory for citation checks.
    manifest = load_json("metadata/document_metadata.json")
    known_ids = {item["document_id"] for item in manifest}
    # Keep per-question result rows and aggregate retrieval measures.
    rows = []
    recall_values = []
    reciprocal_ranks = []
    valid_citations = 0
    total_citations = 0
    # Run the same local page search for every golden question.
    for example in questions:
        # Include historical pages only in the reviewer-scoped evaluation.
        results = search_synthetic_pack(example["question"], None, 5, "claims_reviewer")
        # Compare top-five document IDs against expected source IDs.
        expected = set(example.get("expected_sources", []))
        found = {item["document_id"] for item in results}
        # Score Recall@5 only when the question has a labelled answer source.
        recall = len(expected & found) / len(expected) if expected else None
        # Find the first relevant document for reciprocal rank.
        first_rank = next((rank for rank, item in enumerate(results, start=1) if item["document_id"] in expected), None)
        # Use zero when no expected source appears in the ranked page list.
        reciprocal_rank = 1 / first_rank if first_rank else 0.0 if expected else None
        # Validate every citation against the source manifest and page values.
        citation_rows = [{"document_id": item["document_id"], "section": item["section"]} for item in results]
        valid_rows = [item for item in citation_rows if item["document_id"] in known_ids and isinstance(item["section"], int) and item["section"] >= 1]
        valid_citations += len(valid_rows)
        total_citations += len(citation_rows)
        # Add measured values and expected answerability to the baseline rows.
        rows.append({"id": example["id"], "question": example["question"], "expected_sources": sorted(expected), "retrieved_sources": [item["document_id"] for item in results], "recall_at_5": recall, "mrr": reciprocal_rank, "unanswerable": bool(example.get("unanswerable", False)), "citation_validity": len(valid_rows) == len(citation_rows), "citations": citation_rows})
        # Keep only answerable questions in the source-retrieval averages.
        if expected:
            recall_values.append(recall)
            reciprocal_ranks.append(reciprocal_rank)
    # Report a separate baseline from the production Chroma/BM25 comparison.
    return {"question_count": len(questions), "answerable_count": len(recall_values), "unanswerable_count": sum(bool(item.get("unanswerable")) for item in questions), "retrieval_method": "deterministic lexical search over the included synthetic PDFs", "recall_at_5": round(sum(recall_values) / len(recall_values), 4) if recall_values else 0, "mrr": round(sum(reciprocal_ranks) / len(reciprocal_ranks), 4) if reciprocal_ranks else 0, "citation_validity": round(valid_citations / total_citations, 4) if total_citations else 1.0, "citation_count": total_citations, "faithfulness": "not scored offline; needs answer generation review", "relevance": "not scored offline; needs answer generation review", "abstention_accuracy": "not scored offline; no generated answers in this baseline", "per_question": rows}


# Run ten deterministic tool contract cases and return a pass scorecard.
def evaluate_tools() -> dict:
    # Load the seven source-repository tool tests as the first cases.
    cases = load_json("evaluation/tool_test_cases.json")
    # Add three validation and citation cases to reach the project phase target of ten.
    cases.extend([
        {"test_id": "T08", "tool": "get_claim_details", "input": {"claim_id": ""}, "expected": "INVALID_ARGUMENT"},
        {"test_id": "T09", "tool": "lookup_policy_coverage", "input": {"policy_number": "POLICY-5004", "incident_date": "bad-date", "damage_type": "front_bumper"}, "expected": "INVALID_ARGUMENT"},
        {"test_id": "T10", "tool": "search_knowledge", "input": {"query": "documents required before surveyor inspection", "source_types": ["sop"], "top_k": 5}, "expected": "cited_sop"},
    ])
    # Keep each case's result and pass/fail reason in the report.
    rows = []
    # Run each case using the deterministic local functions, without a model.
    for case in cases:
        # Route claim lookup, coverage, and repair calculations by tool name.
        if case["tool"] == "get_claim_details":
            result = get_claim_details(**case["input"])
        elif case["tool"] == "lookup_policy_coverage":
            result = lookup_policy_coverage(**case["input"])
        elif case["tool"] == "calculate_repair_estimate":
            result = calculate_estimate(**case["input"])
        else:
            result = {"ok": True, "results": search_synthetic_pack(**case["input"])}
        # Match the result envelope to the source fixture's expected label.
        expected = case["expected"]
        if expected == "success":
            passed = result.get("ok") and result.get("claim", {}).get("claim_id") == "CLM-1004"
        elif expected in {"CLAIM_NOT_FOUND", "POLICY_NOT_FOUND", "INVALID_ARGUMENT", "VALIDATION_ERROR"}:
            passed = result.get("error_code") == expected
        elif expected in {"needs_review", "not_covered"}:
            passed = result.get("coverage_result") == expected
        elif expected == "deterministic_total":
            first = calculate_estimate(**case["input"])
            second = calculate_estimate(**case["input"])
            passed = first.get("ok") and first["total"] == second["total"] and first["total"] > 0
        else:
            passed = result.get("results") and result["results"][0]["document_id"].startswith("SOP-")
        # Keep a concise result summary without dumping synthetic PII-like detail.
        rows.append({"test_id": case["test_id"], "tool": case["tool"], "passed": bool(passed), "expected": expected})
    # Summarize contract correctness over the complete ten-case set.
    return {"case_count": len(rows), "passed": sum(row["passed"] for row in rows), "accuracy": round(sum(row["passed"] for row in rows) / len(rows), 4), "cases": rows}


# Compare the project routing function against all eight synthetic scenarios.
def evaluate_routing() -> dict:
    # Load the eight fixture scenarios and matching claim records.
    scenarios = load_json("agent_scenarios/claim_workflow_scenarios.json")
    # Evaluate one expected route for each sample claim.
    rows = []
    for scenario in scenarios:
        # Get the scenario's structured claim row.
        claim = get_claim(scenario["claim_id"])
        # Apply the same deterministic policy function used by the tool server.
        policy = lookup_policy_coverage(claim["policy_number"], claim["incident_date"], claim["damage_type"])
        # Route from the actual claim and tool result, not the expected label.
        actual = route_claim(claim, policy)
        # Compare with the expected route supplied by the fictional fixture.
        rows.append({"scenario_id": scenario["scenario_id"], "claim_id": scenario["claim_id"], "expected": scenario["expected_route"], "actual": actual, "passed": actual == scenario["expected_route"]})
    # Return route accuracy and all eight inspectable cases.
    return {"case_count": len(rows), "passed": sum(row["passed"] for row in rows), "accuracy": round(sum(row["passed"] for row in rows) / len(rows), 4), "cases": rows}


# Verify all three human review choices in a temporary SQLite ledger.
def evaluate_review_branches() -> dict:
    # Keep evaluation decisions out of the user's local demo review database.
    old_path = reliability.REVIEW_DB
    with tempfile.TemporaryDirectory() as temporary_dir:
        # Point review helpers to a disposable synthetic database.
        reliability.REVIEW_DB = Path(temporary_dir) / "reviews.sqlite"
        # Exercise approve, override, and request-more-information separately.
        decisions = ["approve", "override", "request_more_information"]
        rows = []
        for index, decision in enumerate(decisions):
            # Create an independent preliminary recommendation for this branch.
            request = reliability.create_review_request(f"assessment-review-{index}", f"CLM-100{index + 1}", "human_review", "Synthetic preliminary report", ["POL-001:1"])
            # Record a named sample reviewer action with a reason.
            result = reliability.record_review_decision(request["review_id"], decision, "reviewer-1", "Sample reviewer reason for this branch.", "Proceed after inspection" if decision == "override" else None, ["additional inspection report"] if decision == "request_more_information" else None)
            # Confirm the original recommendation remains in the audit record.
            passed = result["original_request"]["recommendation"] == "human_review" and result["decision"] == decision
            rows.append({"decision": decision, "passed": passed, "audit_complete": reliability.review_audit(request["review_id"])["ok"]})
        # Restore the project's review database path after the isolated check.
        reliability.REVIEW_DB = old_path
    # Report the three branch outcomes separately from retrieval/tool scores.
    return {"case_count": len(rows), "passed": sum(row["passed"] for row in rows), "branches": rows}


# Run five failures against retry, fallback, and idempotency contracts.
def evaluate_reliability() -> dict:
    # Use one temporary SQLite store for the duplicate-request test.
    old_path = reliability.REVIEW_DB
    with tempfile.TemporaryDirectory() as temporary_dir:
        reliability.REVIEW_DB = Path(temporary_dir) / "reviews.sqlite"
        # Confirm a transient timeout recovers on its second attempt.
        calls = {"count": 0}
        async def transient_once():
            calls["count"] += 1
            if calls["count"] == 1:
                raise TimeoutError("simulated once")
            return "ok"
        async def no_wait(_seconds):
            return None
        recovered = asyncio.run(reliability.run_with_retry(transient_once, base_delay=0, sleep=no_wait)) == "ok"
        # Confirm repeated timeouts stop after the initial call and two retries.
        calls = {"count": 0}
        async def always_timeout():
            calls["count"] += 1
            raise TimeoutError("simulated outage")
        try:
            asyncio.run(reliability.run_with_retry(always_timeout, base_delay=0, sleep=no_wait))
            retry_cap = False
        except TimeoutError:
            retry_cap = calls["count"] == 3
        # Confirm a validation error is called once and never retried.
        calls = {"count": 0}
        async def invalid_request():
            calls["count"] += 1
            raise ValueError("invalid input")
        try:
            asyncio.run(reliability.run_with_retry(invalid_request, base_delay=0, sleep=no_wait))
            no_retry_validation = False
        except ValueError:
            no_retry_validation = calls["count"] == 1
        # Confirm model failure preserves citations and exposes a safe status.
        fallback_result = reliability.citation_fallback([{"source": "POL-001", "section": 1}], TimeoutError())
        fallback = fallback_result["generation_available"] is False and fallback_result["citations"][0]["source"] == "POL-001"
        # Confirm a repeated request with one idempotency key returns one ID.
        first = reliability.create_review_request("retry-idempotency", "CLM-1004", "human_review", "Synthetic review", ["POL-001:1"])
        second = reliability.create_review_request("retry-idempotency", "CLM-1004", "human_review", "Synthetic review", ["POL-001:1"])
        idempotency = first["review_id"] == second["review_id"] and second["reused"]
        # Restore the normal local database path after the disposable suite.
        reliability.REVIEW_DB = old_path
    # Return five explicit failure checks with a simple total.
    cases = {"transient_timeout_recovers": recovered, "retry_cap_is_two": retry_cap, "validation_error_not_retried": no_retry_validation, "generation_fallback_keeps_citations": fallback, "review_request_is_idempotent": idempotency}
    return {"case_count": len(cases), "passed": sum(cases.values()), "cases": cases}


# Run scorecards, write the baseline report, and return its location.
def main() -> None:
    # Let a learner compare current results with a saved report or reset it.
    parser = argparse.ArgumentParser(description="Run the project phase release scorecards and compare regressions.")
    parser.add_argument("--baseline", type=Path, default=REPORT_PATH)
    parser.add_argument("--output", type=Path, default=REPORT_PATH.with_name("release_latest.json"))
    parser.add_argument("--refresh-baseline", action="store_true")
    arguments = parser.parse_args()
    # Assemble the independent scorecards requested in the project phase project guide.
    report = {"created_at": datetime.now(timezone.utc).isoformat(), "synthetic_data_only": True, "retrieval": evaluate_retrieval(), "tools": evaluate_tools(), "workflow_routing": evaluate_routing(), "human_review": evaluate_review_branches(), "reliability": evaluate_reliability(), "answer_quality_note": "Faithfulness, relevance, and generated-answer abstention were not scored; use python3.13 -m scripts.evaluate --answer-quality for the optional Gemini judge."}
    # Select aggregate metrics that can be compared consistently between runs.
    metrics = {"retrieval_recall_at_5": report["retrieval"]["recall_at_5"], "retrieval_mrr": report["retrieval"]["mrr"], "tool_accuracy": report["tools"]["accuracy"], "routing_accuracy": report["workflow_routing"]["accuracy"], "human_review_branches": report["human_review"]["passed"], "reliability_cases_passed": report["reliability"]["passed"]}
    # Compare a normal run with the previous saved baseline when one exists.
    if arguments.baseline.exists() and not arguments.refresh_baseline:
        previous = json.loads(arguments.baseline.read_text(encoding="utf-8"))
        previous_metrics = {"retrieval_recall_at_5": previous["retrieval"]["recall_at_5"], "retrieval_mrr": previous["retrieval"]["mrr"], "tool_accuracy": previous["tools"]["accuracy"], "routing_accuracy": previous["workflow_routing"]["accuracy"], "human_review_branches": previous["human_review"]["passed"], "reliability_cases_passed": previous["reliability"]["passed"]}
        report["comparison_to_baseline"] = {key: {"baseline": previous_metrics[key], "current": value, "change": round(value - previous_metrics[key], 4)} for key, value in metrics.items()}
        output_path = arguments.output
    # Create the baseline on the first run or when explicitly refreshed.
    else:
        output_path = arguments.baseline
    # Make the chosen report folder if needed before saving.
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Save one machine-readable report without overwriting a baseline by default.
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    # Print the scorecard counts and artifact path for the release checklist.
    print(json.dumps({"report": str(output_path.relative_to(PROJECT)), "retrieval_questions": report["retrieval"]["question_count"], "retrieval_recall_at_5": report["retrieval"]["recall_at_5"], "retrieval_mrr": report["retrieval"]["mrr"], "tools": report["tools"]["passed"], "tool_cases": report["tools"]["case_count"], "routing": report["workflow_routing"]["passed"], "routing_cases": report["workflow_routing"]["case_count"], "review_branches": report["human_review"]["passed"], "review_cases": report["human_review"]["case_count"], "reliability": report["reliability"]["passed"], "reliability_cases": report["reliability"]["case_count"]}, indent=2))


# Run the suite only when invoked as a command-line script.
if __name__ == "__main__":
    # Generate and save the baseline scorecard artifact.
    main()
