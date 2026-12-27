"""GitChangeSet failure modes: each one names its cause and the next step."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import CommandResult
from specguard.infrastructure.git_changes import NUMSTAT, GitChangeSet
from specguard.infrastructure.git_cli import git_argv
from tests.conftest import change_set, git
from tests.fake_runners import fake_git

VERIFY = git_argv("rev-parse", "--verify", "--quiet", "HEAD^{commit}")
DIFF = git_argv(*NUMSTAT, "HEAD", "--")
OWNERSHIP = "fatal: detected dubious ownership in repository\nTo add an exception, call:\n\tgit x\n"


def test_repo_without_initial_commit_is_rejected(empty_git_repo: Path) -> None:
    """With no commit, HEAD cannot resolve and the error says how to create one."""
    (empty_git_repo / "a.py").write_text("a = 1\n", encoding="utf-8")
    hint = (
        r"'HEAD' does not resolve to a commit: .* no initial commit yet\. .*git commit -m baseline"
    )
    with pytest.raises(CommandExecutionError, match=hint):
        change_set(empty_git_repo).changes_since("HEAD")


def test_unknown_base_ref_is_rejected(git_repo: Path) -> None:
    """An unknown ref is named, and a complete clone gets no advice to fetch more history."""
    with pytest.raises(CommandExecutionError) as error:
        change_set(git_repo).changes_since("no-such-branch")
    assert "'no-such-branch' does not resolve to a commit: check the name" in str(error.value)
    assert "unshallow" not in str(error.value)


def test_base_missing_from_a_shallow_clone_suggests_fetching_history(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """A pinned base that a depth-1 clone never fetched is not a missing initial commit."""
    base = git(git_repo, "rev-parse", "HEAD").strip()
    git(git_repo, "commit", "-q", "--allow-empty", "-m", "later work")
    clone = tmp_path_factory.mktemp("ci") / "clone"
    git(git_repo, "clone", "-q", "--depth", "1", git_repo.as_uri(), str(clone))
    with pytest.raises(CommandExecutionError, match=r"clone is shallow\. .*git fetch --unshallow"):
        change_set(clone).changes_since(base)


def test_plain_directory_is_rejected(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Outside any repository the error says so, instead of blaming the ref."""
    plain = tmp_path_factory.mktemp("plain")
    with pytest.raises(
        CommandExecutionError, match=r"plain\d*' is not inside a git repository\. Run `git init`"
    ):
        change_set(plain).changes_since("HEAD")


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (
            CommandResult(exit_code=127, stderr="git: command not found on the PATH"),
            r"git could not be started \(git: command not found on the PATH\)\. Install git",
        ),
        (CommandResult(exit_code=124, timed_out=True), "git rev-parse failed: timed out"),
        (
            CommandResult(exit_code=128, stderr=OWNERSHIP),
            "git rev-parse failed: fatal: detected dubious ownership in repository To add",
        ),
    ],
)
def test_git_that_cannot_answer_is_not_reported_as_a_missing_commit(
    tmp_path: Path, failure: CommandResult, message: str
) -> None:
    """A missing git, a timeout and git's own refusals each keep their real cause."""
    runner = fake_git(tmp_path, {VERIFY: failure})
    with pytest.raises(CommandExecutionError, match=message):
        GitChangeSet(runner, tmp_path).resolve_commit("HEAD")


@pytest.mark.parametrize(
    ("failure", "detail"),
    [
        (CommandResult(exit_code=128, stderr="fatal: bad object\n"), "fatal: bad object"),
        (CommandResult(exit_code=124, timed_out=True), "timed out"),
    ],
)
def test_git_command_failures_raise(tmp_path: Path, failure: CommandResult, detail: str) -> None:
    """A failing or hanging git diff raises with stderr or 'timed out', after the ref check."""
    runner = fake_git(tmp_path, {DIFF: failure})
    with pytest.raises(CommandExecutionError, match=f"git diff failed: {detail}"):
        GitChangeSet(runner, tmp_path, timeout_s=3).changes_since("HEAD")
    assert runner.calls[0] == (VERIFY, 3)
