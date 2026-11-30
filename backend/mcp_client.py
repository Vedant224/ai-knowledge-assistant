from contextlib import AsyncExitStack
import json
import logging
from pathlib import Path
import sys
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp import types as mcp_types
from mcp.client.stdio import stdio_client

import config

logger = logging.getLogger(__name__)


def _extract_text_blocks(content: list[Any] | None) -> list[str]:
    """Return non-empty text strings from TextContent blocks."""
    texts: list[str] = []
    for block in content or []:
        if isinstance(block, mcp_types.TextContent) and block.text.strip():
            texts.append(block.text)
    return texts


class MCPClient:
    """Manages an async stdio MCP ClientSession across the FastAPI lifespan."""

    def __init__(
        self,
        server_script: Path | None = None,
        cwd: Path | None = None,
    ) -> None:
        self._server_script = (
            server_script or (config.BACKEND_DIR / "mcp_server.py")
        ).resolve()
        self._cwd = (cwd or config.BACKEND_DIR).resolve()
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None

    async def start(self) -> None:
        """Spawn mcp_server.py over stdio and initialize the MCP ClientSession."""
        if self._session is not None:
            return

        # Official MCP stdio_client + ClientSession pattern:
        # https://py.sdk.modelcontextprotocol.io/
        server_params = StdioServerParameters(
            command=sys.executable,
            args=[str(self._server_script)],
            cwd=str(self._cwd),
        )
        stack = AsyncExitStack()
        try:
            read, write = await stack.enter_async_context(stdio_client(server_params))
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
        except Exception:
            await stack.aclose()
            raise

        self._stack = stack
        self._session = session
        logger.info("MCP stdio session started (%s)", self._server_script.name)

    async def close(self) -> None:
        """Close the MCP ClientSession and terminate the stdio subprocess."""
        stack = self._stack
        self._stack = None
        self._session = None
        if stack is not None:
            await stack.aclose()
            logger.info("MCP stdio session closed")

    async def __aenter__(self) -> "MCPClient":
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Call an MCP tool and return its dictionary result."""
        if self._session is None:
            raise RuntimeError("MCP client session is not started.")

        result = await self._session.call_tool(name=name, arguments=arguments or {})
        if getattr(result, "is_error", False):
            error_texts = _extract_text_blocks(getattr(result, "content", None))
            detail = "; ".join(error_texts) or f"MCP tool '{name}' failed."
            raise RuntimeError(detail)

        structured = getattr(result, "structured_content", None)
        if structured is not None:
            return dict(structured) if isinstance(structured, dict) else {"result": structured}

        for text in _extract_text_blocks(getattr(result, "content", None)):
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else {"result": parsed}

        raise RuntimeError(f"MCP tool '{name}' returned no structured or JSON content.")
