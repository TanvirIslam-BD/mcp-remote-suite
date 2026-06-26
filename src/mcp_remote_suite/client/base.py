"""Base MCP HTTP client with pure protocol logic — no GUI/LLM dependencies.

Connects to a FastMCP server over Streamable HTTP and exposes thin async
wrappers over the protocol primitives (tools, resources, prompts). Higher
layers (GUI, AI host) build on this without re-implementing transport.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

logger = logging.getLogger(__name__)


class MCPHTTPClient:
    """Async MCP client over Streamable HTTP.

    Usable either explicitly (``await client.connect()`` / ``await
    client.cleanup()``) or as an async context manager::

        async with MCPHTTPClient(url, roots) as client:
            tools = await client.list_tools()
    """

    def __init__(self, server_url: str, roots_dir: str, timeout: float = 30.0):
        self.server_url = server_url.rstrip("/")
        self.roots_dir = roots_dir
        self.timeout = timeout
        self.session: ClientSession | None = None
        self.exit_stack = AsyncExitStack()
        self._connected = False
        self._lock = asyncio.Lock()

    async def connect(self) -> None:
        """Connect and initialize the session. Safe to call concurrently."""
        if self._connected:
            return
        async with self._lock:
            if self._connected:  # re-check after acquiring the lock
                return
            mcp_url = f"{self.server_url}/mcp"
            logger.info("Connecting to MCP server at %s", mcp_url)
            read, write, _ = await self.exit_stack.enter_async_context(
                streamablehttp_client(mcp_url)
            )
            self.session = await self.exit_stack.enter_async_context(
                ClientSession(read, write)
            )
            await self.session.initialize()
            self._connected = True
            logger.info("MCP session initialized")

    def _require_session(self) -> ClientSession:
        if self.session is None:
            raise RuntimeError("Client is not connected; call connect() first")
        return self.session

    async def list_tools(self) -> list[Any]:
        """List all available tools from the server."""
        result = await self._require_session().list_tools()
        return result.tools

    async def call_tool(self, tool_name: str, arguments: dict) -> Any:
        """Execute a tool on the server (returns the raw ``CallToolResult``)."""
        return await self._require_session().call_tool(tool_name, arguments)

    async def list_resources(self) -> list[Any]:
        """List all available resource templates from the server."""
        result = await self._require_session().list_resource_templates()
        return result.resourceTemplates

    async def read_resource(self, uri: str) -> Any:
        """Read a resource by URI (returns the raw ``ReadResourceResult``)."""
        return await self._require_session().read_resource(uri)

    async def list_prompts(self) -> list[Any]:
        """List all available prompts from the server."""
        result = await self._require_session().list_prompts()
        return result.prompts

    async def get_prompt(self, prompt_name: str, arguments: dict) -> Any:
        """Render a prompt template (returns the raw ``GetPromptResult``)."""
        return await self._require_session().get_prompt(prompt_name, arguments)

    async def cleanup(self) -> None:
        """Close the session and HTTP connection."""
        await self.exit_stack.aclose()
        self._connected = False
        self.session = None

    async def __aenter__(self) -> MCPHTTPClient:
        await self.connect()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.cleanup()
