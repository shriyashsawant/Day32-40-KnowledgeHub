"""A tiny LangGraph node that calls the separate local MCP server process."""

# Import JSON parsing for the MCP text-content fallback response.
import json
# Import executable and typing helpers for the stdio MCP client.
import sys
from typing import Any, TypedDict
# Import the standard MCP Python client and subprocess configuration.
from mcp import ClientSession, StdioServerParameters
# Import stdio transport for the independently running server process.
from mcp.client.stdio import stdio_client
# Import graph start/end labels and the typed graph builder.
from langgraph.graph import END, START, StateGraph


# Keep the small adapter state explicit and inspectable.
class MCPClaimState(TypedDict, total=False):
    # Carry the claim ID supplied by the calling workflow.
    claim_id: str
    # Store the typed MCP result returned by the claim tool.
    claim_result: dict[str, Any]


# Read an SDK result as a dictionary regardless of structured-content support.
def _response_dict(result) -> dict[str, Any]:
    # Use the native structured response when the transport returns it.
    if getattr(result, "structuredContent", None) is not None:
        return result.structuredContent
    # Decode the JSON body from the first text result.
    for item in getattr(result, "content", []):
        if getattr(item, "text", None):
            return json.loads(item.text)
    # Treat missing content as a controlled integration failure.
    return {"ok": False, "error_code": "EMPTY_TOOL_RESPONSE"}


# Implement one LangGraph node that calls the MCP claim tool through stdio.
async def mcp_claim_node(state: MCPClaimState) -> dict[str, Any]:
    # Configure a separate MCP server process using this Python environment.
    parameters = StdioServerParameters(command=sys.executable, args=["-m", "scripts.day38_mcp_server"])
    # Launch the server subprocess and connect to its protocol streams.
    async with stdio_client(parameters) as (read_stream, write_stream):
        # Create a session for initialization and tool discovery/invocation.
        async with ClientSession(read_stream, write_stream) as session:
            # Enforce a simple ten-second deadline for protocol setup.
            import asyncio
            await asyncio.wait_for(session.initialize(), timeout=10)
            # Call the exact same MCP tool that the independent client uses.
            response = await asyncio.wait_for(session.call_tool("get_claim_details", {"claim_id": state["claim_id"]}), timeout=10)
            # Return only the node's changed field to the graph state.
            return {"claim_result": _response_dict(response)}


# Compile a one-node graph to show the MCP integration boundary concretely.
def build_mcp_claim_graph():
    # Create a small typed graph for the MCP claim lookup.
    builder = StateGraph(MCPClaimState)
    # Register the async MCP adapter as the graph's only action node.
    builder.add_node("mcp_claim_lookup", mcp_claim_node)
    # Begin with the claim lookup.
    builder.add_edge(START, "mcp_claim_lookup")
    # Finish after the remote tool response is attached to state.
    builder.add_edge("mcp_claim_lookup", END)
    # Return the compiled graph to callers and tests.
    return builder.compile()


# Build one reusable graph for the command-line and test examples.
MCP_CLAIM_GRAPH = build_mcp_claim_graph()
