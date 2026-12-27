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


@dataclass(frozen=True)
class ToolDoc:
    """One tool as the server advertises it.

    Attributes:
        description: What the agent reads before calling the tool.
        parameters: Each parameter's description, "" when the schema has none.
        required: The parameters that have no default.
    """

    description: str
    parameters: dict[str, str]
    required: frozenset[str]


@dataclass(frozen=True)
class Manual:
    """Everything a real client is told before it calls anything.

    Attributes:
        instructions: The server's instructions.
        tools: The advertised tools, by name.
    """

    instructions: str
    tools: dict[str, ToolDoc]


def read_manual() -> Manual:
    """Connect a real MCP client and return the instructions and tool list it receives."""

    async def go() -> Manual:
        """Open a session, then read the instructions and every tool's input schema."""
        async with Client(mcp_server.mcp) as client:
            instructions, tools = client.instructions, await client.list_tools()
        docs = {
            tool.name: ToolDoc(
                description=tool.description or "",
                parameters={
                    name: schema.get("description", "")
                    for name, schema in tool.input_schema["properties"].items()
                },
                required=frozenset(tool.input_schema.get("required", ())),
            )
            for tool in tools
        }
        return Manual(instructions=instructions or "", tools=docs)

    return asyncio.run(go())
