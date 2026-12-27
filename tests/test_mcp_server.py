"""MCP tools tested in-process through a real fastmcp Client (no mocks)."""

import logging
from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError

from specguard.adapters import mcp_server
from specguard.adapters.wiring import ROOT_ENV
from specguard.infrastructure.fs_repository import FsSpecRepository
from tests.cli_helpers import init_committed_spec
from tests.conftest import git
from tests.mcp_helpers import Arguments, ask, call, read_manual

CALC, CART = "specs/calc.spec.yaml", "specs/cart.spec.yaml"
PROPOSAL: Arguments = {
    "spec_id": "cart",
    "touches": ["cart.py", "tests/test_cart.py"],
    "intent": "Two checkouts of one cart never double-charge.",
    "check_cmd": "git --version",
}
EVERY_TOOL: tuple[tuple[str, Arguments], ...] = (
    ("frame_task", {"rough_idea": "fix the calc rounding"}),
    ("get_active_spec", {}),
    ("log_assumption", {"text": "UTC everywhere"}),
    ("verify_implementation", {}),
    ("init_spec", PROPOSAL),
)


@pytest.fixture
def project(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide a committed project with an approved active spec, exposed via $SPECGUARD_ROOT."""
    init_committed_spec(git_repo)
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    return git_repo


def test_lists_exactly_five_tools() -> None:
    """The server advertises exactly the five documented tools."""
    assert set(read_manual().tools) == {tool for tool, _ in EVERY_TOOL}


def test_get_active_spec_says_whether_this_exact_text_is_approved(project: Path) -> None:
    """An approval covers one exact text: after any edit the agent is told to ask again."""
    approved = call("get_active_spec")
    with (project / CALC).open("a", encoding="utf-8") as spec_file:
        spec_file.write("# edited after approval\n")
    edited = call("get_active_spec")
    assert (approved["path"], approved["approved"], edited["approved"]) == (CALC, True, False)
    assert "verify_implementation" in str(approved["next_step"])
    assert "specguard approve" in str(edited["next_step"])


def test_init_spec_returns_an_unapproved_proposal_pinned_to_head(project: Path) -> None:
    """init_spec answers with the file to show the user, and the base is always HEAD."""
    status, head = call("init_spec", PROPOSAL), git(project, "rev-parse", "HEAD").strip()
    assert (status["path"], status["approved"]) == (CART, False)
    assert f'base_ref: "{head}"' in (project / CART).read_text("utf-8")


@pytest.mark.parametrize("change", [{"base": "HEAD~1"}, {"check_cmd": None}])
def test_agents_cannot_choose_the_base_or_leave_the_command_out(
    project: Path, change: Arguments
) -> None:
    """init_spec takes no base (old commits must not count as work) and no default command."""
    arguments = {key: value for key, value in {**PROPOSAL, **change}.items() if value is not None}
    with pytest.raises(ToolError):
        call("init_spec", arguments)
    assert not (project / CART).exists()


def test_no_tool_result_reveals_a_fingerprint(project: Path) -> None:
    """The digest an approval records never reaches the agent, by name or by value."""
    seen = "".join(ask(tool, arguments).wire for tool, arguments in EVERY_TOOL)
    digests = [FsSpecRepository(project).load_spec(path).fingerprint for path in (CALC, CART)]
    assert (CALC in seen, CART in seen) == (True, True)
    assert [word for word in ("fingerprint", *digests) if word in seen] == []


def test_log_assumption_persists(project: Path) -> None:
    """log_assumption attributes to the active spec and writes the durable log."""
    assert call("log_assumption", {"text": "UTC everywhere"})["spec_id"] == "calc"
    assert "UTC everywhere" in (project / ".specguard/assumptions.jsonl").read_text("utf-8")


def test_verify_implementation_fail_then_pass(project: Path) -> None:
    """verify_implementation fails before the work and passes after it."""
    assert call("verify_implementation")["passed"] is False
    (project / "calc.py").write_text("def f() -> int:\n    return 1\n", encoding="utf-8")
    assert call("verify_implementation")["passed"] is True


def test_agents_cannot_switch_off_gates_with_a_mode(project: Path) -> None:
    """The MCP tool takes no mode: authoring mode (locked tests editable) is human-only."""
    with pytest.raises(ToolError):
        call("verify_implementation", {"mode": "authoring"})


def test_domain_errors_are_tool_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Domain errors reach the agent as MCP tool errors that name the agent's next step."""
    monkeypatch.setenv(ROOT_ENV, str(tmp_path))
    with pytest.raises(ToolError, match="No active spec in project root") as caught:
        call("get_active_spec")
    assert str(caught.value).endswith("MCP: call frame_task, then init_spec.")


def test_main_serves_with_logs_on_stderr_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """main() honours SPECGUARD_LOG_LEVEL, and what is logged while serving stays off stdout."""
    logger = logging.getLogger("specguard")
    monkeypatch.setenv(mcp_server.LOG_LEVEL_ENV, "debug")
    mcp_server.main(run=lambda: logger.debug("serving"))
    captured = capsys.readouterr()
    # The handler writes to this test's captured stderr, which is closed when the test ends.
    logger.handlers.clear()
    assert logger.level == logging.DEBUG
    assert (captured.out, "DEBUG specguard: serving" in captured.err) == ("", True)
