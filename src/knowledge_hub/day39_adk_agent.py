"""Tiny Google ADK comparison agent for claim context and cited local search."""

# Import Google's documented lightweight Python agent abstraction.
from google.adk.agents.llm_agent import Agent
# Import the same deterministic local services used by the API agent.
from knowledge_hub.claims_service import get_claim_details, search_synthetic_pack
# Reuse the project's selected Gemini model name.
from knowledge_hub.settings import CHAT_MODEL

# Define only the two tools required for the Day 39 comparison exercise.
def search_knowledge(query: str) -> dict:
    """Expose local cited policy/SOP search to the optional ADK comparison."""
    return {"ok": True, "results": search_synthetic_pack(query, role="claims_officer")}


root_agent = Agent(
    # Name this small independent proof of concept.
    name="knowledgehub_claim_context",
    # Reuse the project's existing Gemini chat model setting.
    model=CHAT_MODEL,
    # Keep the agent limited to concise claim context and source evidence.
    description="Summarizes one fictional motor claim with local citations.",
    # Require tool-backed facts and make evidence limitations explicit.
    instruction="For every claim-summary request, call get_claim_details and then call search_knowledge using the returned damage type. Cite claim fields with the claim ID and cite document facts with document_id and section from search_knowledge. Never decide or settle a claim; say when evidence is unavailable.",
    # Give ADK the same local Python services used by the API agent.
    tools=[get_claim_details, search_knowledge],
)
