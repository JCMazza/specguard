"""Paths dropped from the index (`git rm --cached`) while their file stays on disk."""

from pathlib import Path

from specguard.domain.results import FileChange
from tests.conftest import change_set, git


def _commit(root: Path, path: str, text: str) -> None:
    """Commit one file with the given text."""
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", path)


def test_git_lists_a_dropped_file_as_deleted_and_untracked_at_once(git_repo: Path) -> None:
    """The state the tests below start from: one unchanged file, two contradictory records."""
    git(git_repo, "rm", "-q", "--cached", "README.md")
    assert git(git_repo, "diff", "--numstat", "HEAD") == "0\t1\tREADME.md\n"
    assert git(git_repo, "ls-files", "--others") == "README.md\n"


def test_dropped_but_unchanged_file_is_not_a_change(git_repo: Path) -> None:
    """Content that still equals the base is no change, whatever the index says."""
    git(git_repo, "rm", "-q", "--cached", "README.md")
    assert change_set(git_repo).changes_since("HEAD") == ()


def test_dropped_and_edited_file_is_reported_once_with_its_real_counts(git_repo: Path) -> None:
    """One record, counted against the base copy: not a deletion plus a whole new file."""
    _commit(git_repo, "tests/test_login.py", "one\ntwo\nthree\n")
    git(git_repo, "rm", "-q", "--cached", "tests/test_login.py")
    (git_repo / "tests" / "test_login.py").write_text("one\n2\nthree\nfour\n", encoding="utf-8")
    assert change_set(git_repo).changes_since("HEAD") == (
        FileChange(path="tests/test_login.py", added=2, deleted=1),
    )


def test_dropped_file_keeps_a_root_relative_path_in_a_subdirectory_root(git_repo: Path) -> None:
    """In a monorepo package the record is named like every other path: relative to the package."""
    _commit(git_repo, "pkg/a.py", "a = 1\n")
    git(git_repo, "rm", "-q", "--cached", "pkg/a.py")
    (git_repo / "pkg" / "a.py").write_text("a = 2\n", encoding="utf-8")
    assert change_set(git_repo / "pkg").changes_since("HEAD") == (
        FileChange(path="a.py", added=1, deleted=1),
    )


def test_dropped_and_deleted_file_is_a_plain_deletion(git_repo: Path) -> None:
    """With the file gone from disk too, only git's deletion record remains."""
    git(git_repo, "rm", "-q", "--cached", "README.md")
    (git_repo / "README.md").unlink()
    assert change_set(git_repo).changes_since("HEAD") == (FileChange(path="README.md", deleted=1),)
