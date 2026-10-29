"""MCP server tested in-process through a real fastmcp Client (no mocks)."""

import asyncio
import json
import logging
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


def test_lists_exactly_three_tools() -> None:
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


def test_frame_task_then_init_spec_full_cycle(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An agent frames a rough idea, then locks the triage answers into an active spec."""
    (git_repo / "cart.py").write_text("def update_cart(): return 1\n", encoding="utf-8")
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    frame = _call("frame_task", {"rough_idea": "race in cart update"})
    assert frame["slug"] == "race-cart-update"
    assert str(frame["agent_instruction"]).startswith("STOP.")
    arguments: dict[str, object] = {
        "spec_id": "race-cart-update",
        "touches": ["cart.py"],
        "intent": "Serialize concurrent updates.",
    }
    spec = _call("init_spec", arguments)
    assert (spec["id"], spec["intent"], spec["title"]) == (
        "race-cart-update",
        "Serialize concurrent updates.",
        "race-cart-update",
    )
    assert _call("get_active_spec")["path"] == "specs/race-cart-update.spec.yaml"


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
    assert _call("verify_implementation", {"mode": "authoring"})["passed"] is True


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
    monkeypatch.setattr(mcp_server.mcp, "run", lambda: served.append(True))
    mcp_server.main()
    assert served == [True]
    assert logging.getLogger("specguard").level == logging.DEBUG
