"""Helpers for driving the MCP server in-process through a real fastmcp Client (no mocks)."""

import asyncio
import json
from dataclasses import dataclass

from fastmcp import Client

from specguard.adapters import mcp_server

Arguments = dict[str, object]


@dataclass(frozen=True)
class Answer:
    """What an agent receives from one tool call.

    Attributes:
        payload: The structured result.
        wire: Every content block and the structured result, as one JSON text.
    """

    payload: dict[str, object]
    wire: str


def ask(tool: str, arguments: Arguments | None = None) -> Answer:
    """Call a tool through a real MCP client session and return all the agent is sent."""

    async def go() -> Answer:
        """Open a session, call the tool, keep its structured result and its wire text."""
        async with Client(mcp_server.mcp) as client:
            result = await client.call_tool(tool, arguments or {})
        payload: dict[str, object] | None = result.structured_content
        assert payload is not None
        blocks = "".join(block.model_dump_json() for block in result.content)
        return Answer(payload=payload, wire=blocks + json.dumps(payload))

    return asyncio.run(go())


def call(tool: str, arguments: Arguments | None = None) -> dict[str, object]:
    """Call a tool through a real MCP client session and return its structured result."""
    return ask(tool, arguments).payload


def tool_names() -> set[str]:
    """Return the names of the tools the server advertises to a real client."""

    async def go() -> set[str]:
        """Open a session and list the tools."""
        async with Client(mcp_server.mcp) as client:
            return {tool.name for tool in await client.list_tools()}

    return asyncio.run(go())
