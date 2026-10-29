"""GitChangeSet against real repositories, plus scripted failure modes."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import CommandResult
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from tests.conftest import git
from tests.fake_runners import FakeCommandRunner

VERIFY = ("git", "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
DIFF = ("git", "-c", "core.quotepath=off", "diff", "--name-only", "HEAD", "--")


def _changes(root: Path) -> GitChangeSet:
    """Build a GitChangeSet that runs real git in root."""
    return GitChangeSet(SubprocessRunner(root))


def test_clean_repo_has_no_changes(git_repo: Path) -> None:
    """A freshly committed repo reports nothing."""
    assert _changes(git_repo).changed_files("HEAD") == ()


def test_reports_modified_staged_untracked_and_unicode(git_repo: Path) -> None:
    """Modified, staged, untracked and non-ASCII paths are all reported, sorted."""
    (git_repo / "README.md").write_text("edited\n", encoding="utf-8")
    (git_repo / "src").mkdir()
    (git_repo / "src" / "new.py").write_text("x = 1\n", encoding="utf-8")
    (git_repo / "café.py").write_text("y = 2\n", encoding="utf-8")
    (git_repo / "staged.py").write_text("z = 3\n", encoding="utf-8")
    git(git_repo, "add", "staged.py")
    assert _changes(git_repo).changed_files("HEAD") == (
        "README.md",
        "café.py",
        "src/new.py",
        "staged.py",
    )


def test_committed_work_is_visible_against_older_base(git_repo: Path) -> None:
    """Work committed after the base is still visible; against HEAD it is not."""
    base = git(git_repo, "rev-parse", "HEAD").strip()
    (git_repo / "feature.py").write_text("f = 1\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "feature")
    assert _changes(git_repo).changed_files(base) == ("feature.py",)
    assert _changes(git_repo).changed_files("HEAD") == ()


def test_gitignored_files_are_excluded(git_repo: Path) -> None:
    """Ignored files never count as changes."""
    (git_repo / ".gitignore").write_text("*.log\n", encoding="utf-8")
    (git_repo / "debug.log").write_text("noise\n", encoding="utf-8")
    assert _changes(git_repo).changed_files("HEAD") == (".gitignore",)


def test_resolve_commit_returns_full_sha(git_repo: Path) -> None:
    """HEAD and branch names resolve to the same 40-character sha that git reports."""
    sha = git(git_repo, "rev-parse", "HEAD").strip()
    assert _changes(git_repo).resolve_commit("HEAD") == sha
    assert _changes(git_repo).resolve_commit("main") == sha
    assert len(sha) == 40


def test_repo_without_initial_commit_is_rejected(empty_git_repo: Path) -> None:
    """With no commit, HEAD cannot resolve and the error says how to fix it."""
    (empty_git_repo / "a.py").write_text("a = 1\n", encoding="utf-8")
    with pytest.raises(CommandExecutionError, match="initial commit"):
        _changes(empty_git_repo).changed_files("HEAD")


def test_unknown_base_ref_is_rejected(git_repo: Path) -> None:
    """A base ref that names nothing is reported by name."""
    with pytest.raises(CommandExecutionError, match="'no-such-branch' does not resolve"):
        _changes(git_repo).changed_files("no-such-branch")


def test_not_a_git_repository(tmp_path: Path) -> None:
    """A plain directory is rejected rather than reported as unchanged."""
    with pytest.raises(CommandExecutionError):
        _changes(tmp_path).changed_files("HEAD")


@pytest.mark.parametrize(
    ("failure", "detail"),
    [
        (CommandResult(exit_code=128, stderr="fatal: bad object\n"), "fatal: bad object"),
        (CommandResult(exit_code=124, timed_out=True), "timed out"),
    ],
)
def test_git_command_failures_raise(failure: CommandResult, detail: str) -> None:
    """A failing or hanging git diff raises with stderr or 'timed out'."""
    runner = FakeCommandRunner({DIFF: failure})
    with pytest.raises(CommandExecutionError, match=f"git diff failed: {detail}"):
        GitChangeSet(runner, timeout_s=3).changed_files("HEAD")
    assert runner.calls[0] == (VERIFY, 3)
