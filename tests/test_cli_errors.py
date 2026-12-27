"""CLI error paths: every expected failure exits 2 with one clean line, no traceback."""

from pathlib import Path

import pytest

from specguard.adapters.cli import app
from specguard.adapters.cli_support import EXIT_ERROR
from tests.cli_helpers import INTENT, RUNNER, init_committed_spec, run_cli


@pytest.mark.parametrize(
    "args",
    [
        ("show",),
        ("check",),
        ("use", "missing.spec.yaml"),
        ("init", "Bad Id", "-t", "a", *INTENT),
        ("init", "blank", "-t", "a", "--intent", " \n"),
    ],
)
def test_expected_errors_exit_2_without_traceback(git_repo: Path, args: tuple[str, ...]) -> None:
    """Domain errors are rendered as `error: ...` with exit code 2."""
    code, out = run_cli(git_repo, *args)
    assert code == EXIT_ERROR
    assert "error:" in out
    assert "Traceback" not in out


def test_no_active_spec_names_the_root_that_was_searched(git_repo: Path) -> None:
    """Run from the wrong directory, the error shows which project specguard looked in."""
    code, out = run_cli(git_repo, "check")
    searched = f"No active spec in project root '{git_repo.resolve()}'. CLI: `specguard init <id>`"
    assert code == EXIT_ERROR
    assert " ".join(searched.split()) in " ".join(out.split())


def test_init_without_initial_commit_is_a_clean_error(empty_git_repo: Path) -> None:
    """A repo with no commit gets actionable guidance, and no spec is written."""
    code, out = run_cli(empty_git_repo, "init", "calc", "-t", "calc.py", *INTENT)
    assert code == EXIT_ERROR
    assert "initial commit" in out
    assert not (empty_git_repo / "specs").exists()


def test_init_with_unknown_base_is_a_clean_error(git_repo: Path) -> None:
    """An unknown --base names the bad ref."""
    code, out = run_cli(git_repo, "init", "calc", "-t", "calc.py", *INTENT, "--base", "nope")
    assert code == EXIT_ERROR
    assert "'nope' does not resolve" in out


def test_blank_assumption_is_rejected(git_repo: Path) -> None:
    """Whitespace-only assumptions exit 2."""
    init_committed_spec(git_repo)
    assert run_cli(git_repo, "assumptions", "-a", "   ")[0] == EXIT_ERROR


def test_usage_errors(tmp_path: Path) -> None:
    """Bad --root, a missing --touch or --intent and no command at all are usage errors."""
    assert RUNNER.invoke(app, ["-C", str(tmp_path / "missing"), "show"]).exit_code == EXIT_ERROR
    for incomplete in (["x", *INTENT], ["x", "-t", "a.py"]):
        result = RUNNER.invoke(app, ["-C", str(tmp_path), "init", *incomplete])
        assert result.exit_code == EXIT_ERROR
        assert not (tmp_path / "specs").exists()
    assert RUNNER.invoke(app, []).exit_code == EXIT_ERROR
