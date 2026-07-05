import os

from mcp.server.fastmcp import FastMCP


mcp = FastMCP(
    "OpenFOAMCFDSimulator",
    host=os.getenv("MCP_HOST", "0.0.0.0"),
    port=int(os.getenv("MCP_PORT", "50001")),
)
