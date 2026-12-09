"""Verify one LangGraph node can call the separate MCP process."""

# Import asyncio for LangGraph's async invocation path.
import asyncio
# Import the one-node MCP adapter graph.
from knowledge_hub.day38_mcp_graph import MCP_CLAIM_GRAPH


# Confirm the graph receives the same claim data as a direct MCP client.
def test_langgraph_node_invokes_mcp_claim_tool():
    # Run the graph against the locally installed MCP server process.
    state = asyncio.run(MCP_CLAIM_GRAPH.ainvoke({"claim_id": "CLM-1004"}))
    # Check the connected tool returned the expected stable record.
    assert state["claim_result"]["ok"] is True
    assert state["claim_result"]["claim"]["claim_id"] == "CLM-1004"
