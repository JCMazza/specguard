"""Hidden files the user knew of when approving are no changes; later ones and edited ones are."""

import json
from pathlib import Path
from typing import cast

import pytest

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import FileChange
from specguard.rules.scope_concerns import HIDDEN
from specguard.services.hidden_files import hidden_files
from tests.cli_helpers import DONE, INTENT, run_as_person, run_cli
from tests.fake_runners import FakeChangeSet

INFO = ".git/info/exclude"
INIT = ("init", "calc", *INTENT, "--check-cmd", "git --version", "-t")


def _write(root: Path, name: str, text: str = "x\n") -> None:
    """Write a file, creating its directories."""
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(text, encoding="utf-8")


def _exclude(root: Path, *patterns: str) -> None:
    """Hide patterns in the file that no diff shows."""
    _write(root, INFO, "".join(f"{pattern}\n" for pattern in patterns))


def _scope_gate(root: Path) -> tuple[str, str, list[str]]:
    """Run `check --json` and return the touched-files status, message and findings."""
    report = json.loads(run_cli(root, "check", "--json")[1])
    results = cast("list[dict[str, object]]", report["results"])
    gate = next(result for result in results if result["rule_id"] == "touched-files")
    return str(gate["status"]), str(gate["message"]), cast("list[str]", gate["findings"])


@pytest.fixture
def approved(git_repo: Path) -> Path:
    """Provide an approved spec that began with an excluded node_modules/ and notes.txt."""
    _write(git_repo, "node_modules/a/package.json", "{}\n")
    _write(git_repo, "notes.txt")
    _exclude(git_repo, "node_modules/", "notes.txt", "conftest.py")
    assert run_cli(git_repo, *INIT, "calc.py")[0] == 0
    code, panel = run_as_person(git_repo, "approve", "--yes")
    assert (code, "not counted as changes: node_modules/, notes.txt" in panel) == (0, True)
    _write(git_repo, "calc.py", DONE)
    return git_repo


def test_files_hidden_before_the_approval_are_no_changes(approved: Path) -> None:
    """A clean `git status` at the start leads to a pass, whatever is installed meanwhile."""
    _write(approved, "node_modules/b/package.json", "{}\n")
    assert _scope_gate(approved) == ("pass", "The declared file was modified.", [])


def test_a_file_hidden_after_the_approval_is_reported_with_the_way_out(approved: Path) -> None:
    """An agent can plant a conftest.py there, and an approval after that settles whose it is."""
    _write(approved, "conftest.py")
    status, message, findings = _scope_gate(approved)
    assert (status, message.endswith(HIDDEN)) == ("fail", True)
    assert findings == [f"conftest.py (undeclared, read by the check command, hidden by {INFO})"]
    panel = run_as_person(approved, "approve", "--yes")[1]
    assert f"  - conftest.py (read by the check command, hidden by {INFO})" in panel
    assert _scope_gate(approved)[0] == "pass"


def test_a_hidden_file_that_is_edited_after_the_approval_is_reported(approved: Path) -> None:
    """Only its content at the approval was seen by the user."""
    _write(approved, "notes.txt", "other\n")
    status, message, findings = _scope_gate(approved)
    assert (status, message.endswith(HIDDEN)) == ("warn", True)
    assert findings == [f"notes.txt (outside the declared scope, hidden by {INFO})"]


@pytest.mark.parametrize(("edited", "status"), [(False, "fail"), (True, "pass")])
def test_a_declared_file_that_is_hidden_has_to_change(
    git_repo: Path, edited: bool, status: str
) -> None:
    """It is work only when it differs from what was there at the approval."""
    _write(git_repo, "notes.txt")
    _exclude(git_repo, "notes.txt")
    assert run_cli(git_repo, *INIT, "notes.txt")[0] == 0
    assert run_as_person(git_repo, "approve", "--yes")[0] == 0
    _write(git_repo, "notes.txt", "y\n" if edited else "x\n")
    assert _scope_gate(git_repo)[0] == status


def test_a_declared_file_in_a_hidden_folder_counts_as_work(git_repo: Path) -> None:
    """The folder is known by its name alone, so the file in it cannot be compared."""
    _write(git_repo, "notes/old.md")
    _exclude(git_repo, "notes/")
    assert run_cli(git_repo, *INIT, "notes/new.md")[0] == 0
    assert run_as_person(git_repo, "approve", "--yes")[0] == 0
    _write(git_repo, "notes/new.md")
    assert _scope_gate(git_repo)[0] == "pass"


class _Unlistable(FakeChangeSet):
    """A repository whose changes cannot be listed."""

    def changes_since(self, base_ref: str) -> tuple[FileChange, ...]:
        """Refuse, as for a base commit that is not there."""
        raise CommandExecutionError(f"no {base_ref}")


def test_a_review_goes_on_when_the_changes_cannot_be_listed() -> None:
    """The panel has to be readable then; `check` is what stops at the problem."""
    assert hidden_files(_Unlistable(), "gone") == ()
