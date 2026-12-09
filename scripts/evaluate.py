# Parse options for offline retrieval metrics and optional answer judging.
import argparse
# Load the small golden question set stored as JSON.
import json
# Read paths without relying on shell-specific separators.
from pathlib import Path
# Import the retrieval evaluation harness.
from knowledge_hub.evaluation import evaluate_retrieval

# Create the evaluation command.
parser = argparse.ArgumentParser(description="Compare Day 33 retrieval methods on the golden question set.")
# Allow a custom labeled question file.
parser.add_argument("--questions", type=Path, default=Path("data/evaluation/golden_set.json"))
# Let the learner choose how many passages count as top K.
parser.add_argument("--k", type=int, default=5)
# Keep the Gemini answer-quality judge optional because it makes API calls.
parser.add_argument("--answer-quality", action="store_true", help="Also generate and judge baseline and improved answers")
# Read the command-line options supplied by the learner.
arguments = parser.parse_args()
# Load labeled questions from the JSON file.
examples = json.loads(arguments.questions.read_text(encoding="utf-8"))
# Compare dense, sparse, hybrid RRF, and hybrid plus cross-encoder retrieval.
report = evaluate_retrieval(examples, limit=arguments.k)
# Print the retrieval score and latency comparison.
print(json.dumps(report, indent=2))

# Run optional answer-quality scoring only when the learner requests it.
if arguments.answer_quality:
    # Import the grounded answer chain only when model judging is enabled.
    from knowledge_hub.rag import answer_question, format_context
    # Import the separate answer judge for the RAGAS-equivalent exercise.
    from knowledge_hub.answer_judge import judge_answer
    # Start a place to store baseline and improved answer scores.
    quality_rows = {"baseline_dense": [], "improved_hybrid_reranked": []}
    # Evaluate each example with a dense baseline and the improved pipeline.
    for example in examples:
        # Skip source-free questions because this small judge comparison expects evidence.
        if not example.get("expected_sources"):
            continue
        # Run the simpler dense-only baseline answer.
        baseline = answer_question(example["question"], mode="dense", limit=arguments.k)
        # Run hybrid retrieval followed by the Day 33 cross-encoder.
        improved = answer_question(example["question"], mode="hybrid", limit=arguments.k, rerank_candidates=True)
        # Format the exact baseline passages supplied to the answer model.
        baseline_context = format_context(baseline["retrieved_chunks"])
        # Format the exact improved passages supplied to the answer model.
        improved_context = format_context(improved["retrieved_chunks"])
        # Judge faithfulness and relevance for the baseline answer.
        baseline_scores = judge_answer(example["question"], baseline_context, baseline["answer"])
        # Judge faithfulness and relevance for the improved answer.
        improved_scores = judge_answer(example["question"], improved_context, improved["answer"])
        # Keep question-level baseline evidence for the final report.
        quality_rows["baseline_dense"].append({"question": example["question"], **baseline_scores})
        # Keep question-level improved evidence for the final report.
        quality_rows["improved_hybrid_reranked"].append({"question": example["question"], **improved_scores})
    # Add judge results without replacing the retrieval metrics.
    report["answer_quality"] = quality_rows
    # Print answer-quality results in a second, clearly labeled block.
    print("\nAnswer quality (LLM-as-judge):")
    # Display the per-question scores in JSON.
    print(json.dumps(quality_rows, indent=2))

