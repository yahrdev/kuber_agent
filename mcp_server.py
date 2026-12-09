import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from mcp.server.mcpserver import MCPServer

from config import settings
from llm.prompts import SYSTEM_PROMPT
from mcp_tools import ALL_TOOLS
from shared.logging_setup import setup_logging
from tools.agent_tools import AgentTools, open_agent_tools

# With the stdio transport, stdout is used by the MCP protocol itself.
# Never use print() in the server: all messages go to the log file.
setup_logging(settings.storage.log_file)
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncGenerator[AgentTools]:
    """Opens the cluster connection once, when the server starts.

    Tools get the AgentTools object through ctx.request_context.lifespan_context.
    """
    log.info("Connecting to the cluster")
    with open_agent_tools(settings) as tools:
        yield tools
    log.info("The connection to the cluster is closed")


server = MCPServer(
    name="kubernetes-diagnostics",
    instructions=SYSTEM_PROMPT,
    lifespan=lifespan,
)

for tool in ALL_TOOLS:
    server.add_tool(tool)


if __name__ == "__main__":
    log.info("The MCP server is starting")
    server.run()  # stdio transport
