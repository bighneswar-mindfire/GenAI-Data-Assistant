"""Run the MCP server over stdio: `python -m app.mcp_server`.

stdout carries the protocol, so nothing in this process may print to it. Configuration comes
from the environment / `.env` in the working directory (DATABASE_URL, QDRANT_URL, OLLAMA_*).
"""

from app.mcp_server.server import mcp

if __name__ == "__main__":
    mcp.run("stdio")
