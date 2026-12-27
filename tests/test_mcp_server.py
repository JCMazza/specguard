"""MCP server tested in-process through a real fastmcp Client (no mocks)."""

import asyncio
import json
import logging
import signal
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from specguard.adapters import mcp_server
from specguard.adapters.wiring import ROOT_ENV
from tests.cli_helpers import init_committed_spec


@pytest.fixture
def project(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide a committed project with an active spec, exposed via $SPECGUARD_ROOT."""
    init_committed_spec(git_repo)
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    return git_repo


def _call(tool: str, arguments: dict[str, object] | None = None) -> dict[str, object]:
    """Call a tool through a real MCP client session and decode its JSON payload."""

    async def go() -> dict[str, object]:
        """Open a session, call the tool, return the decoded first content block."""
        async with Client(mcp_server.mcp) as client:
            result = await client.call_tool(tool, arguments or {})
            payload: dict[str, object] = json.loads(result.content[0].text)  # type: ignore[union-attr]
            return payload

    return asyncio.run(go())


def test_lists_exactly_five_tools() -> None:
    """The server advertises exactly the three documented tools."""

    async def names() -> set[str]:
        """Return the advertised tool names."""
        async with Client(mcp_server.mcp) as client:
            return {tool.name for tool in await client.list_tools()}

    assert asyncio.run(names()) == {
        "frame_task",
        "init_spec",
        "get_active_spec",
        "log_assumption",
        "verify_implementation",
    }


def test_get_active_spec(project: Path) -> None:
    """get_active_spec returns the loaded spec including its path."""
    assert _call("get_active_spec")["path"] == "specs/calc.spec.yaml"


def test_log_assumption_persists(project: Path) -> None:
    """log_assumption attributes to the active spec and writes the durable log."""
    assert _call("log_assumption", {"text": "UTC everywhere"})["spec_id"] == "calc"
    assert "UTC everywhere" in (project / ".specguard/assumptions.jsonl").read_text("utf-8")


def test_verify_implementation_fail_then_pass(project: Path) -> None:
    """verify_implementation fails before the work and passes after it."""
    assert _call("verify_implementation")["passed"] is False
    (project / "calc.py").write_text("def f() -> int:\n    return 1\n", encoding="utf-8")
    assert _call("verify_implementation")["passed"] is True


def test_agents_cannot_switch_off_gates_with_a_mode(project: Path) -> None:
    """The MCP tool takes no mode: authoring mode (locked tests editable) is human-only."""
    with pytest.raises(ToolError):
        _call("verify_implementation", {"mode": "authoring"})


def test_domain_errors_surface_as_tool_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Domain errors reach the agent as MCP tool errors carrying the message."""
    monkeypatch.setenv(ROOT_ENV, str(tmp_path))
    with pytest.raises(ToolError, match="No active spec"):
        _call("get_active_spec")


def test_main_configures_stderr_logging_then_serves(monkeypatch: pytest.MonkeyPatch) -> None:
    """main() honours SPECGUARD_LOG_LEVEL and then starts serving."""
    served: list[bool] = []
    monkeypatch.setenv(mcp_server.LOG_LEVEL_ENV, "debug")
    mcp_server.main(run=lambda: served.append(True))
    assert served == [True]
    assert logging.getLogger("specguard").level == logging.DEBUG


@pytest.mark.parametrize("signum", [signal.SIGINT, signal.SIGTERM])
def test_signals_are_handled_while_the_server_runs(signum: signal.Signals) -> None:
    """main() takes over the ending signals, Ctrl+C included, and hands them back at the end."""
    before = signal.getsignal(signum)
    serving: list[bool] = []
    mcp_server.main(run=lambda: serving.append(signal.getsignal(signum) != before))
    assert (serving, signal.getsignal(signum)) == ([True], before)
