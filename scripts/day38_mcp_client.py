"""Discover and call KnowledgeHub tools in a separate MCP server process."""

# Import asyncio for the SDK's asynchronous client operations.
import asyncio
# Import JSON output for readable tool results.
import json
# Import the current MCP client session and stdio process configuration.
from mcp import ClientSession, StdioServerParameters
# Import the SDK helper that launches the server subprocess.
from mcp.client.stdio import stdio_client
# Reuse the bounded retry policy for transient MCP transport failures.
from knowledge_hub.day39_reliability import run_with_retry

# Bound initialization and individual MCP requests to ten seconds.
MCP_TIMEOUT_SECONDS = 10


# Read SDK structured content or decode its JSON text fallback.
def result_data(result):
    # Prefer structuredContent when an SDK transport supplies it.
    if getattr(result, "structuredContent", None) is not None:
        return result.structuredContent
    # MCP servers can return dictionaries as one JSON text block.
    for item in getattr(result, "content", []):
        # Decode the first JSON-looking text item into a normal Python value.
        if getattr(item, "text", None):
            try:
                return json.loads(item.text)
            except json.JSONDecodeError:
                return {"ok": False, "error_code": "INVALID_TOOL_RESPONSE", "message": item.text}
    # Return a stable error if the server produced no result content.
    return {"ok": False, "error_code": "EMPTY_TOOL_RESPONSE"}


# Apply the same explicit timeout to every MCP tool request.
async def call_tool(session, name: str, arguments: dict):
    # Retry only timed-out or explicitly transient failures, at most twice.
    return await run_with_retry(lambda: session.call_tool(name, arguments), timeout_seconds=MCP_TIMEOUT_SECONDS, max_retries=2, base_delay=0.1)


# Open a fresh server process and return its live session for one bounded task.
async def open_session():
    # Use the same Python interpreter as this client process.
    import sys
    # Start the server as a separate local process using the project module.
    parameters = StdioServerParameters(command=sys.executable, args=["-m", "scripts.day38_mcp_server"])
    # Create a stdio transport and expose its context manager to the caller.
    return stdio_client(parameters)


# Discover tools and run the Day 38 two-tool example.
async def demonstrate_tools() -> dict:
    # Start the separate server process and connect over the MCP stdio transport.
    async with await open_session() as (read_stream, write_stream):
        # Establish the protocol session over the process pipes.
        async with ClientSession(read_stream, write_stream) as session:
            # Complete MCP initialization before listing or invoking tools.
            await asyncio.wait_for(session.initialize(), timeout=MCP_TIMEOUT_SECONDS)
            # Read the actual tools and input schemas from the server.
            tool_list = await session.list_tools()
            # Invoke the known fictional claim and source search in sequence.
            claim_result = await call_tool(session, "get_claim_details", {"claim_id": "CLM-1004"})
            search_result = await call_tool(session, "search_knowledge", {"query": "documents required before surveyor inspection", "source_types": ["sop"], "top_k": 5})
            # Return only discoverable schema and tool results for display.
            return {"tools": [{"name": tool.name, "description": tool.description, "input_schema": tool.inputSchema} for tool in tool_list.tools], "claim": result_data(claim_result), "search": result_data(search_result)}


# Run a bounded evidence research path with at most five MCP calls.
async def bounded_research(claim_id: str, max_calls: int = 5) -> dict:
    # Reject invalid budgets before launching the server process.
    if not 1 <= max_calls <= 5:
        raise ValueError("max_calls must be between 1 and 5")
    # Start a fresh server session so this flow is isolated from other runs.
    async with await open_session() as (read_stream, write_stream):
        # Create one protocol client for all bounded calls in this workflow.
        async with ClientSession(read_stream, write_stream) as session:
            # Initialize the client-server protocol first.
            await asyncio.wait_for(session.initialize(), timeout=MCP_TIMEOUT_SECONDS)
            # Track exact calls for the final transparent budget report.
            calls = []
            # Fetch the claim before using its authoritative policy fields.
            claim_result = await call_tool(session, "get_claim_details", {"claim_id": claim_id})
            calls.append("get_claim_details")
            claim = result_data(claim_result)
            # Stop when the claim lookup fails; do not invent missing facts.
            if not claim or not claim.get("ok"):
                return {"ok": False, "error": claim, "calls": calls, "call_count": len(calls)}
            # Return a clearly partial result if the caller allows only one tool call.
            if len(calls) >= max_calls:
                return {"ok": True, "summary": {"claim": claim, "evidence": [], "coverage": None}, "calls": calls, "call_count": len(calls), "complete": False}
            # Search only the relevant policy and procedure source groups.
            evidence = await call_tool(session, "search_knowledge", {"query": f"{claim['claim']['damage_type']} documents required before surveyor inspection", "source_types": ["policy", "sop"], "top_k": 5})
            calls.append("search_knowledge")
            # Use the returned claim fields for the deterministic coverage check.
            if len(calls) < max_calls:
                claim_row = claim["claim"]
                coverage_result = await call_tool(session, "lookup_policy_coverage", {"policy_number": claim_row["policy_number"], "incident_date": claim_row["incident_date"], "damage_type": claim_row["damage_type"]})
                calls.append("lookup_policy_coverage")
                coverage = result_data(coverage_result)
            else:
                coverage = None
            # Keep factual statements paired with the source record supporting them.
            summary = {"claim_id": claim["claim"]["claim_id"], "policy_number": claim["claim"]["policy_number"], "incident_date": claim["claim"]["incident_date"], "coverage": coverage, "evidence": result_data(evidence)}
            # Return citations and the call count so the workflow is inspectable.
            return {"ok": True, "summary": summary, "calls": calls, "call_count": len(calls), "complete": len(calls) == 3}


# Print tool schemas and bounded research results when launched from a shell.
async def main() -> None:
    # Run the discovery and example tools once.
    print(json.dumps(await demonstrate_tools(), indent=2, default=str))
    # Run the bounded workflow for the required sample claim.
    print(json.dumps(await bounded_research("CLM-1004"), indent=2, default=str))


# Use the normal asyncio entry point for the command-line client.
if __name__ == "__main__":
    # Start the asynchronous examples and propagate any failure clearly.
    asyncio.run(main())
