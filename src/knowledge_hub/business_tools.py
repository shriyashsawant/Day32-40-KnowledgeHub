# Import typed literals for the tiny supported business-policy choices.
from typing import Literal
# Import Pydantic validation for tool inputs supplied by a language model.
from pydantic import BaseModel, Field
# Import LangChain's schema-aware tool wrapper.
from langchain_core.tools import StructuredTool
# Import the Day 34 metadata-aware search function for app-controlled source scope.
from knowledge_hub.metadata import metadata_search

# Describe the input accepted by the synthetic policy lookup tool.
class PolicyLookupInput(BaseModel):
    # Restrict lookup requests to known policy topics.
    policy_name: Literal["delayed_baggage", "remote_work"]

# Describe validated inputs for the deterministic coverage rule.
class CoverageCheckInput(BaseModel):
    # Accept only the two claim types shown in the example policy.
    claim_type: Literal["delayed_baggage", "medical"]
    # Require a positive claim amount before applying the rule.
    amount: float = Field(gt=0)
    # Record whether the traveler has the carrier's delay notice.
    has_delay_notice: bool = False
    # Record whether the traveler has receipts.
    has_receipts: bool = False

# Describe inputs for the local KnowledgeHub retrieval tool.
class KnowledgeSearchInput(BaseModel):
    # Accept the original question that should be looked up in the local collection.
    question: str = Field(min_length=1)

# Describe inputs for the small deterministic calculator tool.
class CalculatorInput(BaseModel):
    # Limit arithmetic to operations needed by the lesson.
    operation: Literal["add", "multiply"]
    # Store the first numeric value.
    first: float
    # Store the second numeric value.
    second: float

# Return a fixed sample policy without calling an external service.
def policy_lookup(policy_name: Literal["delayed_baggage", "remote_work"]) -> dict:
    # Return the delayed baggage rule and its sample source.
    if policy_name == "delayed_baggage":
        return {"policy": policy_name, "limit": 500, "currency": "sample units", "requirements": ["carrier delay notice", "receipts"], "source": "sample_docs/enterprise/claims/claim_coverage.md"}
    # Return the remote work rule and its sample source.
    return {"policy": policy_name, "limit": "up to three days each week", "requirements": ["manager approval"], "source": "sample_docs/enterprise/hr/remote_work.md"}

# Apply one deterministic sample coverage rule using ordinary Python.
def coverage_check(claim_type: Literal["delayed_baggage", "medical"], amount: float, has_delay_notice: bool = False, has_receipts: bool = False) -> dict:
    # Require both pieces of evidence and stay within the sample limit for baggage.
    if claim_type == "delayed_baggage":
        # Calculate eligibility from data and return a structured explanation.
        eligible = amount <= 500 and has_delay_notice and has_receipts
        # Explain all rule checks so a reviewer can audit the result.
        return {"claim_type": claim_type, "amount": amount, "eligible": eligible, "checks": {"within_limit": amount <= 500, "has_delay_notice": has_delay_notice, "has_receipts": has_receipts}, "note": "Sample rule only; a real claim still needs a human review."}
    # Do not auto-approve medical claims in this intentionally small example.
    return {"claim_type": claim_type, "amount": amount, "eligible": False, "checks": {"requires_manual_review": True}, "note": "Medical claims require a separate review."}

# Search the existing Chroma collection and return short, cited passages.
def knowledge_search(question: str) -> list[dict]:
    # Use a fixed demo access scope that excludes the restricted security group.
    allowed_groups = ["customer", "hr", "claims"]
    # Retrieve source-aware passages while enforcing the app-selected access scope.
    results = metadata_search(question, limit=3, allowed_groups=allowed_groups)
    # Return only the text and citation fields that a tool-using model needs.
    return [{"text": document.page_content[:700], "source": document.metadata.get("source_id", "unknown"), "page": document.metadata.get("page_number", "unknown")} for document in results]

# Calculate one operation without using a language model.
def calculate(operation: Literal["add", "multiply"], first: float, second: float) -> dict:
    # Add the numbers when the user selected addition.
    if operation == "add":
        return {"operation": operation, "result": first + second}
    # Multiply the numbers for the other allowed operation.
    return {"operation": operation, "result": first * second}

# Build and return the four validated tools that the Day 35 agent can call.
def build_tools() -> list[StructuredTool]:
    # Wrap policy lookup with its typed input schema and a clear description.
    lookup_tool = StructuredTool.from_function(func=policy_lookup, name="policy_lookup", description="Look up one synthetic remote-work or delayed-baggage policy.", args_schema=PolicyLookupInput)
    # Wrap deterministic coverage rules separately from model reasoning.
    coverage_tool = StructuredTool.from_function(func=coverage_check, name="coverage_check", description="Check the synthetic delayed-baggage rule using amount and evidence flags.", args_schema=CoverageCheckInput)
    # Expose Day 32 source-backed RAG search as one simple function.
    search_tool = StructuredTool.from_function(func=knowledge_search, name="knowledge_search", description="Search KnowledgeHub documents and return short passages with source citations.", args_schema=KnowledgeSearchInput)
    # Expose simple arithmetic for the no-policy deterministic demonstration.
    calculator_tool = StructuredTool.from_function(func=calculate, name="calculate", description="Add or multiply two numbers for a simple deterministic request.", args_schema=CalculatorInput)
    # Return the tools in a stable order for reproducible traces.
    return [lookup_tool, coverage_tool, search_tool, calculator_tool]
