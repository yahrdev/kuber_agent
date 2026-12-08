import logging

from mcp.server.mcpserver import MCPServer

from config import settings
from llm.promts import SYSTEM_PROMPT
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from tools.agent_tools import AgentTools, open_agent_tools
from mcp_tools import ALL_TOOLS



# IMPORTANT: in MCP (stdio mode) stdout is used by the protocol itself.
# So in this file we NEVER use print(): it would break the connection.
# All our messages go to the log file instead.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    filename=settings.storage.logs_file,
    encoding="utf-8",
)
log = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncGenerator[AgentTools]:
    # Runs ONCE when the host starts the server.
    log.info("Connecting to the cluster")
    with open_agent_tools(settings) as tools:
        # The server works while we "wait" here on yield.
        # Every tool will get this `tools` box.
        yield tools
    # Runs ONCE when the host stops the server.
    log.info("The connection to the cluster is closed")

server = MCPServer(
    name="kubernetes-diagnostics",
    instructions=SYSTEM_PROMPT,
    lifespan=lifespan
)

# Put every function from mcp_tools.ALL_TOOLS on the "menu".
# This does the same as writing @server.tool() above each function.
for tool in ALL_TOOLS:
    server.add_tool(tool)

if __name__ == "__main__":
    log.info("The MCP server is starting")
    # Without arguments run() uses the stdio transport:
    # the host starts this script and talks to it through stdin/stdout.
    server.run()