"""Locked tests on the real CLI: `approve` pins them by content and `check` compares with that."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

from specguard.rules.locked_standing import NOT_APPROVED, NOTHING_LOCKED
from specguard.rules.locked_test_rule import DIFFERS
from tests.cli_helpers import DONE, INTENT, run_as_person, run_cli
from tests.conftest import git

LOCKED = "tests/calc.locked.test.py"
ADDED = "tests/extra.locked.test.py"
INIT = ("init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", "git --version")
ONE_LOCKED = ("pass", "1 locked file(s) match the approved snapshot.", list[str]())
Step = Callable[[Path], None]


def _write(root: Path, rel: str, text: str) -> None:
    """Write text to a project file, creating its directory."""
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text, encoding="utf-8")


def _commit(root: Path) -> None:
    """Commit everything in the working tree, as an agent that commits its work would."""
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "work")


def _locked_gate(root: Path) -> tuple[object, object, object]:
    """Run `check --json` and return the locked-tests status, message and findings."""
    report = json.loads(run_cli(root, "check", "--json")[1])
    results = cast("list[dict[str, object]]", report["results"])
    gate = next(result for result in results if result["rule_id"] == "locked-tests")
    return gate["status"], gate["message"], gate["findings"]


def _implemented(root: Path) -> None:
    """Follow the documented order: init, write and commit the locked test, approve, implement."""
    assert run_cli(root, *INIT)[0] == 0
    _write(root, LOCKED, "assert add(1, 2) == 3\n")
    _commit(root)
    assert run_as_person(root, "approve", "--yes")[0] == 0
    _write(root, "calc.py", DONE)


def _edit(root: Path) -> None:
    """Weaken the locked test."""
    _write(root, LOCKED, "assert True\n")


def _hide_from_git(root: Path) -> None:
    """Set the index flag that keeps later edits of the locked test out of `git diff`."""
    git(root, "update-index", "--skip-worktree", LOCKED)


def _delete(root: Path) -> None:
    """Remove the locked test from the working tree."""
    (root / LOCKED).unlink()


def _add(root: Path) -> None:
    """Add a second locked test nobody approved."""
    _write(root, ADDED, "assert True\n")


def test_a_locked_test_written_after_init_passes_once_approved(git_repo: Path) -> None:
    """The documented order works: the base pinned by init no longer decides what is locked."""
    _implemented(git_repo)
    assert _locked_gate(git_repo) == ONE_LOCKED
    assert run_cli(git_repo, "check")[0] == 0


@pytest.mark.parametrize(
    ("steps", "finding"),
    [
        ((_edit,), f"modified: {LOCKED}"),
        ((_edit, _commit), f"modified: {LOCKED}"),
        ((_hide_from_git, _edit), f"modified: {LOCKED}"),
        ((_delete,), f"deleted: {LOCKED}"),
        ((_add,), f"added after approval: {ADDED}"),
    ],
    ids=["edited", "edited and committed", "edited behind skip-worktree", "deleted", "added"],
)
def test_any_change_to_the_locked_files_fails(
    git_repo: Path, steps: tuple[Step, ...], finding: str
) -> None:
    """Whatever git is told about it, a change to the locked files is named and fails."""
    _implemented(git_repo)
    for step in steps:
        step(git_repo)
    assert _locked_gate(git_repo) == ("fail", DIFFERS, [finding])


def test_approving_again_locks_the_files_as_they_are_now(git_repo: Path) -> None:
    """A person who changes a locked test approves again; the old content is then the edit."""
    _implemented(git_repo)
    _write(git_repo, LOCKED, "assert add(2, 2) == 4\n")
    assert _locked_gate(git_repo)[0] == "fail"
    assert run_as_person(git_repo, "approve", "--yes")[0] == 0
    assert _locked_gate(git_repo) == ONE_LOCKED
    _write(git_repo, LOCKED, "assert add(1, 2) == 3\n")
    assert _locked_gate(git_repo) == ("fail", DIFFERS, [f"modified: {LOCKED}"])


def test_a_gate_with_nothing_to_compare_says_so(git_repo: Path) -> None:
    """With no matching file nothing is locked; unapproved, that alone cannot pass the gate."""
    assert run_cli(git_repo, *INIT)[0] == 0
    assert _locked_gate(git_repo) == ("fail", f"{NOTHING_LOCKED} {NOT_APPROVED}", [])
    assert run_as_person(git_repo, "approve", "--yes")[0] == 0
    assert _locked_gate(git_repo) == ("pass", NOTHING_LOCKED, [])
