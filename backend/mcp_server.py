from datetime import datetime
import logging
import sys
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import tasks_db

# Log strictly to stderr so stdio JSON-RPC messages on stdout are never corrupted.
logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)

# MCP Python SDK v2 server: https://py.sdk.modelcontextprotocol.io/v2/migration/#fastmcp-renamed-to-mcpserver
mcp = MCPServer("ai-knowledge-assistant")


@mcp.tool()
def create_task(title: str, due_date: str | None = None) -> dict[str, Any]:
    """Create a task in SQLite with an optional ISO date string."""
    try:
        return tasks_db.insert_task(title=title, due_date=due_date)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool()
def get_current_datetime() -> dict[str, str]:
    """Return the current local date and time in ISO 8601 format."""
    local_now = datetime.now().astimezone()
    return {"datetime": local_now.isoformat(timespec="seconds")}


if __name__ == "__main__":
    tasks_db.init_db()
    mcp.run(transport="stdio")
