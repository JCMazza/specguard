"""The real specguard-mcp process, started under a fake home and driven by a real MCP client."""

import asyncio
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError

import specguard
from specguard.adapters.wiring import ROOT_ENV
from specguard.infrastructure.state_location import STATE_DIR_ENV
from tests.conftest import git

# What the `specguard-mcp` console script runs.
SERVE = "from specguard.adapters.mcp_server import main; main()"
# Settings of the person running the suite must not decide what the server does here.
NOT_INHERITED = ("FASTMCP_", "SPECGUARD_", "XDG_")
BANNER_WORDS = ("FastMCP", "https://", "Update available")


@dataclass(frozen=True)
class Start:
    """What one real start of the server showed.

    Attributes:
        identity: The name and version the server gave the client.
        refusal: The error the client received from get_active_spec with no active spec.
        stderr: Everything the process wrote to standard error.
        left_in_home: What exists under the fake home after the process has ended.
    """

    identity: tuple[str, str]
    refusal: str
    stderr: str
    left_in_home: list[str]


def _environment(home: Path, root: Path) -> dict[str, str]:
    """Return this environment with the user's home, and FastMCP's own, moved to home."""
    kept = {key: value for key, value in os.environ.items() if not key.startswith(NOT_INHERITED)}
    moved = {"HOME": home, "USERPROFILE": home, "FASTMCP_HOME": home / "fastmcp"}
    ours = {ROOT_ENV: root, STATE_DIR_ENV: root.parent / "state"}
    return kept | {key: str(path) for key, path in (moved | ours).items()}


async def _drive(transport: StdioTransport) -> tuple[tuple[str, str], str]:
    """Connect, read who the server says it is, and provoke one routine refusal."""
    async with Client(transport) as client:
        info = client.server_info
        assert info is not None
        with pytest.raises(ToolError) as refusal:
            await client.call_tool("get_active_spec")
    return (info.name, info.version), str(refusal.value)


@pytest.fixture(scope="module")
def start(tmp_path_factory: pytest.TempPathFactory) -> Start:
    """Start the server once, the way an MCP client does, and record what it did."""
    base = tmp_path_factory.mktemp("stdio")
    home, root, log = base / "home", base / "project", base / "stderr.log"
    home.mkdir()
    root.mkdir()
    git(root, "init", "-q")
    transport = StdioTransport(
        sys.executable, ["-c", SERVE], _environment(home, root), keep_alive=False, log_file=log
    )
    identity, refusal = asyncio.run(_drive(transport))
    return Start(
        identity=identity,
        refusal=refusal,
        stderr=log.read_text("utf-8", errors="replace"),
        left_in_home=sorted(path.name for path in home.rglob("*")),
    )


def test_the_server_identifies_itself_as_specguard(start: Start) -> None:
    """A client that asks is given specguard's name and version, not FastMCP's."""
    assert start.identity == ("specguard", specguard.__version__)


def test_starting_leaves_nothing_in_the_users_home(start: Start) -> None:
    """FastMCP's update check is off: no version cache, and no other file, appears."""
    assert start.left_in_home == []


def test_the_log_starts_without_an_advert(start: Start) -> None:
    """FastMCP's start-up panel (logo, links, update notice) stays out of the user's MCP log."""
    assert [word for word in BANNER_WORDS if word in start.stderr] == []


def test_a_routine_refusal_is_one_line_for_the_agent_and_in_the_log(start: Start) -> None:
    """The agent gets the message alone; stderr gets one plain line and no traceback."""
    logged = "INFO specguard.adapters.mcp_support: get_active_spec refused: No active spec"
    assert start.refusal.startswith("No active spec in project root")
    assert (logged in start.stderr, "Traceback" in start.stderr) == (True, False)


def test_fastmcp_adds_no_line_of_its_own_to_a_routine_refusal(start: Start) -> None:
    """One refusal, one log line: FastMCP's `Error calling tool` would only repeat it."""
    assert start.stderr.count("get_active_spec") == 1
    assert "Error calling tool" not in start.stderr
