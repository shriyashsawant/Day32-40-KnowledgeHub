# Import argparse for a simple request prompt and step limit.
import argparse
# Import JSON so model decisions and tool results are inspectable.
import json
# Import the Gemini tool-calling loop.
from knowledge_hub.agent import run_tool_assistant
# Import fixed and conditional business workflows.
from knowledge_hub.workflow import run_business_workflow, run_fixed_workflow

# Create a small project phase command line demonstration.
parser = argparse.ArgumentParser(description="Run the project phase bounded KnowledgeHub tool assistant.")
# Accept the natural-language request sent to Gemini.
parser.add_argument("--question", default="How long may a customer return an item?")
# Bound the number of model decisions in the tool loop.
parser.add_argument("--max-steps", type=int, default=3)
# Accept optional sample claim data for the deterministic graph branch.
parser.add_argument("--amount", type=float, default=200)
# Mark whether the sample traveler has a carrier delay notice.
parser.add_argument("--has-delay-notice", action="store_true")
# Mark whether the sample traveler has receipts.
parser.add_argument("--has-receipts", action="store_true")
# Read the user's command line choices.
arguments = parser.parse_args()

# Run the model-selected tool assistant with the configured bounded loop.
assistant_result = run_tool_assistant(arguments.question, max_steps=arguments.max_steps)
# Run the same question through a deterministic fixed sequence for comparison.
fixed_result = run_fixed_workflow(arguments.question)
# Run the LangGraph state workflow through its policy or coverage route.
graph_result = run_business_workflow(arguments.question, amount=arguments.amount, has_delay_notice=arguments.has_delay_notice, has_receipts=arguments.has_receipts)
# Print all three runs so model choice, application execution, and state transitions are visible.
print(json.dumps({"assistant": assistant_result, "fixed_workflow": fixed_result, "langgraph_workflow": graph_result}, indent=2, default=str))
