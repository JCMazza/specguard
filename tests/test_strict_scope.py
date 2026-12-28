"""Undeclared files end to end: a harness file never passes, strict_scope decides on the rest."""

from pathlib import Path

import pytest

from specguard.adapters.cli_support import EXIT_FAILED
from tests.cli_helpers import DONE, INTENT, run_as_person, run_cli
from tests.conftest import git

SPEC = "specs/calc.spec.yaml"
LOCKED = "def test_add() -> None:\n    assert add(2, 2) == 5\n"
SWITCH_OFF = 'collect_ignore_glob = ["*.locked.test.py"]\n'
OUTSIDE = "Files changed outside spec scope"
STEERS = "Undeclared files changed that decide what the check command runs"


def _approved_project(root: Path, *, strict: bool) -> None:
    """Commit a locked test, then an approved spec for calc.py, strict about scope or not.

    The locked test is committed first: written after `init` it would itself be a change
    since the spec's base, and outside its scope.
    """
    (root / "calc.locked.test.py").write_text(LOCKED, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "locked test")
    proposal = ("init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", "git --version")
    assert run_cli(root, *proposal)[0] == 0
    spec = root / SPEC
    written = spec.read_text(encoding="utf-8")
    assert "  strict_scope: false" in written
    if strict:
        spec.write_text(written.replace("strict_scope: false", "strict_scope: true"), "utf-8")
    assert run_as_person(root, "approve", "--yes")[0] == 0
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "spec")


def _work_that_disables_the_locked_test(root: Path) -> None:
    """Do the declared work, and add a conftest.py that makes pytest skip the locked test."""
    (root / "calc.py").write_text(DONE, encoding="utf-8")
    (root / "conftest.py").write_text(SWITCH_OFF, encoding="utf-8")


@pytest.mark.parametrize("strict", [False, True])
def test_a_harness_edit_fails_whatever_strict_scope_says(git_repo: Path, strict: bool) -> None:
    """The locked test is untouched, yet the undeclared conftest.py keeps it from running."""
    _approved_project(git_repo, strict=strict)
    _work_that_disables_the_locked_test(git_repo)
    code, out = run_cli(git_repo, "check")
    assert "- conftest.py (undeclared, read by the check command)" in out
    assert (code, STEERS in out, "VERDICT: FAIL" in out) == (EXIT_FAILED, True, True)


@pytest.mark.parametrize(("strict", "code"), [(False, 0), (True, EXIT_FAILED)])
def test_strict_scope_decides_what_any_other_file_costs(
    git_repo: Path, strict: bool, code: int
) -> None:
    """An undeclared source file is a warning by default and a failure under strict_scope."""
    _approved_project(git_repo, strict=strict)
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    (git_repo / "helper.py").write_text(DONE, encoding="utf-8")
    result, out = run_cli(git_repo, "check")
    assert (result, OUTSIDE in out) == (code, True)
    assert "- helper.py (outside the declared scope)" in out


def test_strict_scope_still_allows_the_assumption_log(git_repo: Path) -> None:
    """Logging an assumption writes inside the project, and is never a scope violation."""
    _approved_project(git_repo, strict=True)
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    assert run_cli(git_repo, "assumptions", "--add", "Ints only")[0] == 0
    code, out = run_cli(git_repo, "check")
    assert (code, OUTSIDE in out, "The declared file was modified" in out) == (0, False, True)
