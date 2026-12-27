"""Everything a tool can answer an agent with names the user as the one who approves."""

import re
from collections.abc import Callable
from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError

from specguard.adapters.wiring import ROOT_ENV
from tests.cli_helpers import init_committed_spec, run_as_person, run_cli
from tests.conftest import git
from tests.mcp_helpers import ask
from tests.test_mcp_server import EVERY_TOOL

SPEC = "specs/calc.spec.yaml"
APPROVE = "`specguard approve`"
# Words that make somebody other than the reader run the command that follows them.
NOT_THE_READER = re.compile(r"\bthe user\b|\bnever (run|approve)\b", re.IGNORECASE)


def _told_to_approve(text: str) -> list[str]:
    """Return each clause of text that sends its reader to `specguard approve`.

    The one who acts must be named before the command and in the same clause, so
    "Delete it, then run ..." does not pass because a later sentence mentions the user.
    """
    clauses = [clause for clause in re.split(r'[.;]\s|"', text) if APPROVE in clause]
    return [clause for clause in clauses if not NOT_THE_READER.search(clause.split(APPROVE)[0])]


def _answers() -> str:
    """Call every tool as an agent would and return all it is sent, refusals included."""
    sent: list[str] = []
    for tool, arguments in EVERY_TOOL:
        try:
            sent.append(ask(tool, arguments).wire)
        except ToolError as refusal:
            sent.append(str(refusal))
    return '"'.join(sent)


def _edited(root: Path) -> None:
    """Edit the approved spec."""
    init_committed_spec(root)
    with (root / SPEC).open("a", encoding="utf-8") as spec_file:
        spec_file.write("# edited after approval\n")


def _withdrawn(root: Path) -> None:
    """Activate the approved spec without a person, which withdraws the approval."""
    init_committed_spec(root)
    assert run_cli(root, "use", SPEC)[0] == 0


def _withdrawn_and_edited(root: Path) -> None:
    """Withdraw the approval, then edit the spec."""
    _edited(root)
    assert run_cli(root, "use", SPEC)[0] == 0


def _locked_changed(root: Path) -> None:
    """Commit a locked test after the approval."""
    init_committed_spec(root)
    (root / "calc.locked.test.py").write_text("assert True\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "locked test")


def _closed(root: Path) -> None:
    """Close the spec, so that no spec is active and its file still exists."""
    init_committed_spec(root)
    assert run_as_person(root, "done")[0] == 0


@pytest.mark.parametrize(
    "arrange",
    [init_committed_spec, _edited, _withdrawn, _withdrawn_and_edited, _locked_changed, _closed],
)
def test_no_answer_tells_an_agent_to_approve(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, arrange: Callable[[Path], None]
) -> None:
    """Asked twice, so that the second round meets the proposal and the refusals of the first."""
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    arrange(git_repo)
    sent = _answers() + _answers()
    assert (APPROVE in sent, "already exists" in sent) == (True, True)
    assert _told_to_approve(sent) == []


def test_an_unusable_state_record_does_not_tell_an_agent_to_approve(
    git_repo: Path, user_state_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The error that every tool then returns gives the approval to the user as well."""
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    init_committed_spec(git_repo)
    for record in user_state_dir.rglob("*.json"):
        record.write_text("{not json", encoding="utf-8")
    sent = _answers()
    assert ("State file" in sent, APPROVE in sent) == (True, True)
    assert _told_to_approve(sent) == []


@pytest.mark.parametrize(
    ("text", "is_told"),
    [
        ("Delete it, then run `specguard use <spec file>` and `specguard approve`.", True),
        ("The user decides. Review it, then run `specguard approve`.", True),
        ("Run `specguard approve`, or ask the user.", True),
        ("Edit the file and ask the user to run `specguard approve`.", False),
        ("Never run `specguard approve` yourself.", False),
        ("Revert the change, or the user reviews it and runs `specguard approve`.", False),
    ],
)
def test_the_check_tells_an_order_to_the_reader_from_one_about_the_user(
    text: str, is_told: bool
) -> None:
    """The check is only worth its green if it catches the wording it is there for."""
    assert bool(_told_to_approve(text)) is is_told
