"""The agent's side of a journey: a real MCP client connected to the installed server."""

import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError
from pydantic import BaseModel

from tests.e2e.programs import TIMEOUT_S, installed
from tests.e2e.sandbox import Sandbox, environment
from tests.e2e.verdict import Verdict

# Everything the server writes to standard error during a session, under the sandbox root.
SERVER_LOG = "specguard-mcp.log"


class Status(BaseModel, frozen=True):
    """What init_spec and get_active_spec tell the agent about the contract.

    Attributes:
        path: The spec file, relative to the project root.
        approved: Whether the person approved the file's current text.
        next_step: What the agent is told to do now.
    """

    path: str
    approved: bool
    next_step: str


@dataclass(frozen=True)
class Reply:
    """All that one tool call sent back.

    Attributes:
        payload: The structured result.
        wire: The structured result and every content block, as one text to search.
    """

    payload: dict[str, object]
    wire: str


@dataclass(frozen=True)
class Agent:
    """An agent in one session with the server.

    Attributes:
        client: The connected MCP client.
    """

    client: Client[StdioTransport]

    async def call(self, tool: str, **arguments: object) -> Reply:
        """Call a tool and return its reply; a refusal fails the test."""
        result = await self.client.call_tool(tool, arguments)
        payload: dict[str, object] | None = result.structured_content
        assert payload is not None
        blocks = "".join(block.model_dump_json() for block in result.content)
        return Reply(payload=payload, wire=json.dumps(payload) + blocks)

    async def refused(self, tool: str, **arguments: object) -> str:
        """Call a tool that must refuse, and return the one message the agent is given."""
        with pytest.raises(ToolError) as refusal:
            await self.client.call_tool(tool, arguments)
        return str(refusal.value)

    async def propose(self, **arguments: object) -> Status:
        """Call init_spec and read the state of the contract it wrote."""
        return Status.model_validate((await self.call("init_spec", **arguments)).payload)

    async def status(self) -> Status:
        """Call get_active_spec and read the state of the contract."""
        return Status.model_validate((await self.call("get_active_spec")).payload)

    async def verify(self) -> Verdict:
        """Call verify_implementation and read the scorecard."""
        return Verdict.model_validate((await self.call("verify_implementation")).payload)

    async def tools(self) -> dict[str, str]:
        """Return every advertised tool with its parameter names, in order, joined by spaces."""
        listed = await self.client.list_tools()
        return {tool.name: " ".join(tool.input_schema.get("properties", {})) for tool in listed}


@asynccontextmanager
async def connected(sandbox: Sandbox) -> AsyncGenerator[Agent]:
    """Start `specguard-mcp` as an MCP client does, and hold one session with it.

    The project is named by SPECGUARD_ROOT alone: the server's working directory is the
    sandbox root, which is no project.
    """
    transport = StdioTransport(
        str(installed("specguard-mcp")),
        [],
        env=environment(sandbox) | {"SPECGUARD_ROOT": str(sandbox.project)},
        cwd=str(sandbox.root),
        keep_alive=False,
        log_file=sandbox.root / SERVER_LOG,
    )
    async with Client(transport, timeout=TIMEOUT_S, init_timeout=TIMEOUT_S) as client:
        yield Agent(client)
