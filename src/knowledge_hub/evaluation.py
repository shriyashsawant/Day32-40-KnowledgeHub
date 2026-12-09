# Import a timer to measure query latency.
from time import perf_counter
# Import simple retrieval methods and optional reranking.
from knowledge_hub.retrieval import dense_search, hybrid_search, sparse_search
# Import cross-encoder reranking for the improved pipeline comparison.
from knowledge_hub.reranking import rerank

# Calculate recall at K as the fraction of expected sources found in the results.
def recall_at_k(expected_sources: set[str], documents, k: int) -> float:
    # Return zero when there are no known relevant sources to compare.
    if not expected_sources:
        return 0.0
    # Collect source IDs from the first K retrieved chunks.
    found_sources = {document.metadata.get("source_id", "") for document in documents[:k]}
    # Divide the number of expected sources found by the expected source count.
    return len(expected_sources & found_sources) / len(expected_sources)

# Calculate reciprocal rank of the first expected source found.
def reciprocal_rank(expected_sources: set[str], documents) -> float:
    # Ignore questions with no known relevant source in this retrieval metric.
    if not expected_sources:
        return 0.0
    # Check each retrieved item in rank order.
    for rank, document in enumerate(documents, start=1):
        # Return the reciprocal of the first relevant rank.
        if document.metadata.get("source_id", "") in expected_sources:
            return 1.0 / rank
    # Return zero when no relevant source appears in the result list.
    return 0.0

# Calculate average precision for distinct relevant sources.
def average_precision(expected_sources: set[str], documents) -> float:
    # Ignore examples without expected source labels.
    if not expected_sources:
        return 0.0
    # Start the count and precision total at zero.
    relevant_found = 0
    precision_total = 0.0
    # Keep already-seen source names so multiple chunks do not inflate scores.
    seen_sources = set()
    # Visit every result in rank order.
    for rank, document in enumerate(documents, start=1):
        # Read the source identifier from this result.
        source = document.metadata.get("source_id", "")
        # Count a relevant source once even when several chunks came from it.
        if source in expected_sources and source not in seen_sources:
            # Remember that this source has already contributed to the score.
            seen_sources.add(source)
            # Increment the number of relevant sources found so far.
            relevant_found += 1
            # Add precision at this position to the total.
            precision_total += relevant_found / rank
    # Average precision across the expected relevant sources.
    return precision_total / len(expected_sources)

# Calculate the three portal metrics and latency for one result list.
def _score_result(question: str, expected: set[str], documents, limit: int, seconds: float) -> dict:
    # Return stable retrieval fields that can be averaged across questions.
    return {"question": question, "recall_at_k": recall_at_k(expected, documents, limit), "mrr": reciprocal_rank(expected, documents), "map": average_precision(expected, documents), "latency_seconds": seconds}

# Evaluate retrieval methods on labeled questions and record latency.
def evaluate_retrieval(examples: list[dict], limit: int = 5, store=None, include_reranking: bool = True) -> dict:
    # Reject an invalid top-K value before making retrieval calls.
    if limit < 1:
        raise ValueError("limit must be at least 1")
    # Keep all four methods separate so their results can be compared fairly.
    methods = {"dense": [], "sparse": [], "hybrid_rrf": [], "hybrid_reranked": []}
    # Process one labeled question at a time.
    for example in examples:
        # Read the exact question used for both retrieval and later generation.
        question = example["question"]
        # Convert expected source names to a set for fast comparisons.
        expected = set(example.get("expected_sources", []))
        # Skip source-free questions in retrieval scores but keep them in the QA examples.
        if not expected:
            continue
        # Retrieve vector-nearest candidates and time the operation.
        start = perf_counter()
        dense_documents = dense_search(question, limit, store)
        dense_seconds = perf_counter() - start
        # Retrieve keyword candidates and time the operation.
        start = perf_counter()
        sparse_documents = sparse_search(question, limit, store)
        sparse_seconds = perf_counter() - start
        # Retrieve combined RRF candidates and time the operation.
        start = perf_counter()
        hybrid_documents = hybrid_search(question, limit * 4, limit * 4, store)
        hybrid_seconds = perf_counter() - start
        # Rerank the combined candidates only when requested for this run.
        if include_reranking and hybrid_documents:
            start = perf_counter()
            reranked_documents = rerank(question, hybrid_documents)[:limit]
            reranked_seconds = perf_counter() - start
        # Reuse the hybrid list when the optional cross-encoder step is disabled.
        else:
            reranked_documents = hybrid_documents[:limit]
            reranked_seconds = 0.0
        # Store one score row for each method using the same source labels.
        methods["dense"].append(_score_result(question, expected, dense_documents, limit, dense_seconds))
        # Store BM25-only scores for comparison.
        methods["sparse"].append(_score_result(question, expected, sparse_documents, limit, sparse_seconds))
        # Store combined dense-plus-keyword RRF scores.
        methods["hybrid_rrf"].append(_score_result(question, expected, hybrid_documents[:limit], limit, hybrid_seconds))
        # Store hybrid retrieval plus cross-encoder scores.
        methods["hybrid_reranked"].append(_score_result(question, expected, reranked_documents, limit, hybrid_seconds + reranked_seconds))
    # Average each metric over answerable questions for compact reporting.
    summary = {}
    # Produce one summary row for every retrieval configuration.
    for name, rows in methods.items():
        # Count questions even when there are none, avoiding division by zero.
        count = len(rows)
        # Average measured fields or report zero when the set is empty.
        summary[name] = {metric: round(sum(row[metric] for row in rows) / count, 4) if count else 0.0 for metric in ("recall_at_k", "mrr", "map", "latency_seconds")}
        # Keep the number of evaluated questions visible in every summary.
        summary[name]["questions"] = count
    # Return per-question results and aggregate means for the report.
    return {"k": limit, "per_question": methods, "summary": summary}

