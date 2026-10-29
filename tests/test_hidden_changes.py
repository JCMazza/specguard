"""Edits hidden from `git diff` by skip-worktree / assume-unchanged are still reported."""

from pathlib import Path

import pytest

from specguard.domain.results import FileChange
from specguard.infrastructure.git_changes import GitChangeSet, flagged_paths
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from tests.conftest import git


def _changes(root: Path, base: str = "HEAD") -> tuple[FileChange, ...]:
    """Return changes since base, computed with real git."""
    return GitChangeSet(SubprocessRunner(root)).changes_since(base)


def _commit_locked_test(root: Path) -> Path:
    """Commit a locked acceptance test and return its path."""
    locked = root / "login.locked.test.py"
    locked.write_text("assert True\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "locked test")
    return locked


def test_parse_ls_files_flags() -> None:
    """'S' (skip-worktree) and lowercase tags (assume-unchanged) are flagged; others not."""
    listing = "H a.py\0S b.py\0h c.py\0s d.py\0M e.py\0"
    assert flagged_paths(listing) == ["b.py", "c.py", "d.py"]


@pytest.mark.parametrize("flag", ["--skip-worktree", "--assume-unchanged"])
def test_flagged_edit_is_reported(git_repo: Path, flag: str) -> None:
    """Editing a flagged file is invisible to git diff but specguard still reports it."""
    locked = _commit_locked_test(git_repo)
    git(git_repo, "update-index", flag, locked.name)
    locked.write_text("assert True  # weakened\n", encoding="utf-8")
    assert git(git_repo, "diff", "--name-only") == ""
    assert _changes(git_repo) == (FileChange(path="login.locked.test.py"),)


def test_flagged_but_unchanged_or_absent_files_are_not_changes(git_repo: Path) -> None:
    """Flags alone mean nothing; a flagged file missing from disk (sparse) is not an edit."""
    locked = _commit_locked_test(git_repo)
    (git_repo / "gone.py").write_text("x = 1\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "gone")
    git(git_repo, "update-index", "--skip-worktree", locked.name, "gone.py")
    (git_repo / "gone.py").unlink()
    assert _changes(git_repo) == ()


def test_flagged_file_added_after_base_is_reported(git_repo: Path) -> None:
    """A flagged file that did not exist at the base commit counts as changed."""
    base = git(git_repo, "rev-parse", "HEAD").strip()
    locked = _commit_locked_test(git_repo)
    git(git_repo, "update-index", "--assume-unchanged", locked.name)
    paths = [change.path for change in _changes(git_repo, base)]
    assert paths == ["login.locked.test.py"]
