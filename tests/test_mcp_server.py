"""MCP server tested in-process through a real fastmcp Client (no mocks)."""

import asyncio
import json
import logging
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from specguard.adapters import mcp_server
from specguard.adapters.cli import app
from specguard.adapters.wiring import ROOT_ENV
from tests.conftest import git
from tests.test_cli import RUNNER


@pytest.fixture
def project(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    RUNNER.invoke(
        app, ["-C", str(git_repo), "init", "calc", "-t", "calc.py", "--check-cmd", "git status"]
    )
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "spec")
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    return git_repo


def _call(tool: str, arguments: dict[str, str] | None = None) -> dict[str, object]:
    async def go() -> dict[str, object]:
        async with Client(mcp_server.mcp) as client:
            result = await client.call_tool(tool, arguments or {})
            payload: dict[str, object] = json.loads(result.content[0].text)  # type: ignore[union-attr]
            return payload

    return asyncio.run(go())


def test_lists_exactly_three_tools() -> None:
    async def names() -> set[str]:
        async with Client(mcp_server.mcp) as client:
            return {tool.name for tool in await client.list_tools()}

    assert asyncio.run(names()) == {"get_active_spec", "log_assumption", "verify_implementation"}


def test_get_active_spec(project: Path) -> None:
    payload = _call("get_active_spec")
    assert payload["path"] == "specs/calc.spec.yaml"


def test_log_assumption_persists(project: Path) -> None:
    assert _call("log_assumption", {"text": "UTC everywhere"})["spec_id"] == "calc"
    assert "UTC everywhere" in (project / ".specguard/assumptions.jsonl").read_text("utf-8")


def test_verify_implementation_fail_then_pass(project: Path) -> None:
    assert _call("verify_implementation")["passed"] is False
    (project / "calc.py").write_text("def f() -> int:\n    return 1\n", encoding="utf-8")
    assert _call("verify_implementation", {"mode": "authoring"})["passed"] is True


def test_domain_errors_surface_as_tool_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(ROOT_ENV, str(tmp_path))
    with pytest.raises(ToolError, match="No active spec"):
        _call("get_active_spec")


def test_main_configures_stderr_logging_then_serves(monkeypatch: pytest.MonkeyPatch) -> None:
    served: list[bool] = []
    monkeypatch.setenv(mcp_server.LOG_LEVEL_ENV, "debug")
    monkeypatch.setattr(mcp_server.mcp, "run", lambda: served.append(True))
    mcp_server.main()
    assert served == [True]
    assert logging.getLogger("specguard").level == logging.DEBUG
