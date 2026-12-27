"""The MCP server's error boundary and its entry point, in-process."""

import logging
import os
import signal
import subprocess
import sys
from pathlib import Path

import fastmcp
import pytest
from fastmcp.exceptions import ToolError

from specguard.adapters import mcp_server
from specguard.adapters.mcp_support import guarded
from specguard.adapters.wiring import ROOT_ENV
from tests.mcp_helpers import Arguments, call

# Prints FastMCP's update-check setting as the environment set it, then as main() leaves it.
BEFORE_AND_AFTER_MAIN = (
    "import fastmcp; from specguard.adapters import mcp_server; "
    "before = fastmcp.settings.check_for_updates; mcp_server.main(run=lambda: None); "
    "print(before, fastmcp.settings.check_for_updates)"
)
PROPOSAL: Arguments = {
    "spec_id": "cart",
    "touches": ["cart.py"],
    "intent": "Two checkouts of one cart never double-charge.",
    "check_cmd": "git --version",
}


@pytest.fixture
def root(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide a committed project without an active spec, exposed via $SPECGUARD_ROOT."""
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    return git_repo


def _refusal(tool: str, arguments: Arguments | None = None) -> str:
    """Return the error text an agent receives from a tool call that is refused."""
    with pytest.raises(ToolError) as caught:
        call(tool, arguments)
    return str(caught.value)


def test_routine_refusals_reach_the_agent_as_the_error_s_own_line(root: Path) -> None:
    """No active spec, invalid touches, an existing spec: each arrives as its message alone."""
    no_spec = _refusal("get_active_spec")
    no_files = _refusal("init_spec", {**PROPOSAL, "touches": []})
    call("init_spec", PROPOSAL)
    duplicate = _refusal("init_spec", PROPOSAL)
    assert no_spec.startswith("No active spec in project root")
    assert no_spec.endswith("MCP: call frame_task, then init_spec.")
    assert no_files.startswith("Invalid spec 'cart': touches:")
    assert duplicate.startswith("Spec 'specs/cart.spec.yaml' already exists.")
    assert [message for message in (no_spec, no_files, duplicate) if "\n" in message] == []


def test_a_refusal_is_logged_in_one_line_with_its_reason(
    root: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The user's MCP log says which tool refused and why, without a traceback."""
    with caplog.at_level(logging.INFO, logger="specguard"):
        message = _refusal("get_active_spec")
    records = [r for r in caplog.records if r.name == "specguard.adapters.mcp_support"]
    assert [(r.levelname, r.getMessage(), r.exc_info) for r in records] == [
        ("INFO", f"get_active_spec refused: {message}", None)
    ]


def test_a_refusal_tells_fastmcp_to_log_it_for_debugging_only(root: Path) -> None:
    """FastMCP logs `Error calling tool` at the level the error carries; ERROR is its default."""
    with pytest.raises(ToolError) as refused:
        guarded(mcp_server.get_active_spec)()
    assert refused.value.log_level == logging.DEBUG


def test_a_bug_is_not_dressed_up_as_a_refusal() -> None:
    """Only expected specguard errors are translated; anything else surfaces as it is."""

    def broken() -> int:
        """Fail the way a programming error would."""
        return 1 // 0

    with pytest.raises(ZeroDivisionError):
        guarded(broken)()


def test_main_serves_quietly_with_logs_on_stderr_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """main() honours SPECGUARD_LOG_LEVEL, logs to stderr, and switches off the update check."""
    logger = logging.getLogger("specguard")
    monkeypatch.setenv(mcp_server.LOG_LEVEL_ENV, "debug")
    mcp_server.main(run=lambda: logger.debug("serving"))
    captured = capsys.readouterr()
    # The handler writes to this test's captured stderr, which is closed when the test ends.
    logger.handlers.clear()
    assert (logger.level, fastmcp.settings.check_for_updates) == (logging.DEBUG, "off")
    assert (captured.out, "DEBUG specguard: serving" in captured.err) == ("", True)


def test_main_switches_off_an_update_check_the_environment_asked_for() -> None:
    """In a process of its own, started with FastMCP told to check, main() leaves it off."""
    asked = os.environ | {"FASTMCP_CHECK_FOR_UPDATES": "prerelease"}
    probe = [sys.executable, "-c", BEFORE_AND_AFTER_MAIN]
    done = subprocess.run(probe, env=asked, capture_output=True, text=True, check=True)
    assert done.stdout.split() == ["prerelease", "off"]


@pytest.mark.parametrize("signum", [signal.SIGINT, signal.SIGTERM])
def test_signals_are_handled_while_the_server_runs(signum: signal.Signals) -> None:
    """main() takes over the ending signals, Ctrl+C included, and hands them back at the end."""
    before = signal.getsignal(signum)
    serving: list[bool] = []
    mcp_server.main(run=lambda: serving.append(signal.getsignal(signum) != before))
    assert (serving, signal.getsignal(signum)) == ([True], before)
