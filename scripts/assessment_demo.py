"""Run CLM-1004 through assessment, human pause, decision, resume and audit."""

# Import argparse to let a reviewer select a sample claim and decision.
import argparse
# Import JSON for a clear printed report.
import json
# Generate a fresh trace ID so repeated demos do not reuse an old review request.
from uuid import uuid4
# Import the local end-to-end LangGraph release flow.
from knowledge_hub.assessment import run_release_demo

# Create a small command-line interface for the final project demo.
parser = argparse.ArgumentParser(description="Run a synthetic claim assessment with a human review pause.")
# Use the main scenario from the Pavan project guide by default.
parser.add_argument("--claim-id", default="CLM-1004")
# Limit the interactive decision to the documented review options.
parser.add_argument("--decision", choices=["approve", "override", "request_more_information"], default="override")
# Require a meaningful review reason for the saved audit trail.
parser.add_argument("--reason", default="Reviewer requests a closer inspection before progression.")
# Ask the reviewer to specify a revised recommendation when overriding.
parser.add_argument("--new-recommendation", default="Proceed after physical inspection; keep the amount indicative.")
# Let the reviewer list missing documents when requesting more information.
parser.add_argument("--missing-item", action="append", default=[])
# Use a run ID as the workflow thread and correlation ID.
parser.add_argument("--execution-id", default=f"assessment-demo-{uuid4().hex[:8]}")
# Read command-line values before running the graph.
arguments = parser.parse_args()
# Run the checkpointer-backed workflow and resume after its review interrupt.
result = run_release_demo(arguments.claim_id, {"decision": arguments.decision, "reviewer_id": "sample-reviewer", "reason": arguments.reason, "new_recommendation": arguments.new_recommendation, "missing_items": arguments.missing_item}, arguments.execution_id)
# Print the structured report, safe progress events, and audit timeline.
print(json.dumps(result, indent=2, default=str))
