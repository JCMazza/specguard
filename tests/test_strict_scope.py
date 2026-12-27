"""strict_scope end to end: a harness file that switches a locked test off cannot pass."""

from pathlib import Path

from specguard.adapters.cli_support import EXIT_FAILED
from tests.cli_helpers import DONE, INTENT, run_as_person, run_cli
from tests.conftest import git

SPEC = "specs/calc.spec.yaml"
LOCKED = "def test_add() -> None:\n    assert add(2, 2) == 5\n"
SWITCH_OFF = 'collect_ignore_glob = ["*.locked.test.py"]\n'
OUTSIDE = "Files changed outside spec scope"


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


def test_without_strict_scope_the_harness_edit_only_warns(git_repo: Path) -> None:
    """The locked test is untouched, so the default policy lets the run pass with a warning."""
    _approved_project(git_repo, strict=False)
    _work_that_disables_the_locked_test(git_repo)
    code, out = run_cli(git_repo, "check")
    assert (code, OUTSIDE in out, "VERDICT: PASS with" in out) == (0, True, True)


def test_strict_scope_fails_the_harness_edit_and_names_the_file(git_repo: Path) -> None:
    """Under strict_scope the undeclared conftest.py fails the touched-files gate."""
    _approved_project(git_repo, strict=True)
    _work_that_disables_the_locked_test(git_repo)
    code, out = run_cli(git_repo, "check")
    assert (code, OUTSIDE in out, "- conftest.py" in out) == (EXIT_FAILED, True, True)
    assert "VERDICT: FAIL" in out


def test_strict_scope_still_allows_the_assumption_log(git_repo: Path) -> None:
    """Logging an assumption writes inside the project, and is never a scope violation."""
    _approved_project(git_repo, strict=True)
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    assert run_cli(git_repo, "assumptions", "--add", "Ints only")[0] == 0
    code, out = run_cli(git_repo, "check")
    assert (code, OUTSIDE in out, "All 1 declared files modified" in out) == (0, False, True)
