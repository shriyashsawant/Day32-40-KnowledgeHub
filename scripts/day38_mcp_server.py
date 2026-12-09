"""Run the tiny KnowledgeHub MCP server over standard input and output."""

# Import the supported MCP SDK server helper.
from mcp.server.fastmcp import FastMCP
# Import the three existing business-service wrappers.
from knowledge_hub.day38_mcp_tools import get_claim_details as service_get_claim_details
from knowledge_hub.day38_mcp_tools import lookup_policy_coverage as service_lookup_policy_coverage
from knowledge_hub.day38_mcp_tools import search_knowledge as service_search_knowledge

# Create one named MCP server for local assistant integrations.
server = FastMCP("KnowledgeHub")


# Register the claim lookup and preserve its stable structured result.
@server.tool()
def get_claim_details(claim_id: str) -> dict:
    """Read a fictional claim by ID; returns CLAIM_NOT_FOUND for an unknown ID."""
    # Delegate to the shared Python function used by the local project.
    return service_get_claim_details(claim_id)


# Register deterministic policy checking without asking an LLM to decide cover.
@server.tool()
def lookup_policy_coverage(policy_number: str, incident_date: str, damage_type: str) -> dict:
    """Apply synthetic policy date and damage rules; ambiguous cases need review."""
    # Delegate to the shared deterministic rule implementation.
    return service_lookup_policy_coverage(policy_number, incident_date, damage_type)


# Register bounded source search and pass a fixed trusted role for this demo.
@server.tool()
def search_knowledge(query: str, source_types: list[str] | None = None, top_k: int = 5) -> dict:
    """Search the local indexed corpus and return short passages with citations."""
    # Read the role from configuration rather than accepting it from the model.
    import os
    # Default to claims officer, which cannot access historical case material.
    trusted_role = os.getenv("KNOWLEDGEHUB_MCP_ROLE", "claims_officer")
    # Run the shared role-checked search function with the trusted role.
    return service_search_knowledge(query, source_types, top_k, trusted_role)


# Start the standard MCP stdio transport when this module runs as a process.
if __name__ == "__main__":
    # Keep stdout reserved for MCP protocol messages.
    server.run(transport="stdio")
