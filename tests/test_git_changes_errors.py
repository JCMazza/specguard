"""GitChangeSet failure modes: unresolvable bases, non-repos and failing git calls."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import CommandResult
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.git_cli import git_argv
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from tests.fake_runners import FakeCommandRunner

VERIFY = ("git", "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
DIFF = git_argv("diff", "--numstat", "-z", "--no-renames", "--relative", "HEAD", "--")


def test_repo_without_initial_commit_is_rejected(empty_git_repo: Path) -> None:
    """With no commit, HEAD cannot resolve and the error says how to fix it."""
    (empty_git_repo / "a.py").write_text("a = 1\n", encoding="utf-8")
    with pytest.raises(CommandExecutionError, match="initial commit"):
        GitChangeSet(SubprocessRunner(empty_git_repo)).changes_since("HEAD")


def test_unknown_base_ref_is_rejected(git_repo: Path) -> None:
    """An unknown ref is named in the error."""
    with pytest.raises(CommandExecutionError, match="'no-such-branch' does not resolve"):
        GitChangeSet(SubprocessRunner(git_repo)).changes_since("no-such-branch")


def test_plain_directory_is_rejected(tmp_path_factory: pytest.TempPathFactory) -> None:
    """A directory outside any repository is rejected rather than reported as unchanged."""
    plain = tmp_path_factory.mktemp("plain")
    with pytest.raises(CommandExecutionError, match="cannot read the project: fatal: not a git"):
        GitChangeSet(SubprocessRunner(plain)).changes_since("HEAD")


@pytest.mark.parametrize(
    ("failure", "detail"),
    [
        (CommandResult(exit_code=128, stderr="fatal: bad object\n"), "fatal: bad object"),
        (CommandResult(exit_code=124, timed_out=True), "timed out"),
    ],
)
def test_git_command_failures_raise(failure: CommandResult, detail: str) -> None:
    """A failing or hanging git diff raises with stderr or 'timed out', after the ref check."""
    runner = FakeCommandRunner({DIFF: failure})
    with pytest.raises(CommandExecutionError, match=f"git diff failed: {detail}"):
        GitChangeSet(runner, timeout_s=3).changes_since("HEAD")
    assert runner.calls[0] == (VERIFY, 3)
