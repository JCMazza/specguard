"""GitChangeSet against real repositories, plus numstat parsing and scripted failures."""

import sys
from pathlib import Path

import pytest

from specguard.domain.results import FileChange
from specguard.infrastructure.git_changes import GitChangeSet, parse_numstat
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from tests.conftest import git


def _changes(root: Path) -> GitChangeSet:
    """Build a GitChangeSet that runs real git in root."""
    return GitChangeSet(SubprocessRunner(root))


def _paths(root: Path, base: str = "HEAD") -> tuple[str, ...]:
    """Return just the changed paths since base."""
    return tuple(change.path for change in _changes(root).changes_since(base))


def test_parse_numstat_handles_binary_and_empty_output() -> None:
    """'-' counts (binary) become 0, and empty output yields no changes."""
    assert parse_numstat("3\t1\ta.py\0-\t-\tlogo.png\0") == [
        FileChange(path="a.py", added=3, deleted=1),
        FileChange(path="logo.png"),
    ]
    assert parse_numstat("") == []


def test_clean_repo_has_no_changes(git_repo: Path) -> None:
    """A freshly committed repo reports nothing."""
    assert _changes(git_repo).changes_since("HEAD") == ()


def test_reports_line_counts_untracked_and_unicode(git_repo: Path) -> None:
    """Edits carry line counts; staged, untracked and non-ASCII paths are all reported, sorted."""
    (git_repo / "README.md").write_text("edited\nmore\n", encoding="utf-8")
    (git_repo / "src").mkdir()
    (git_repo / "src" / "new.py").write_text("x = 1\n", encoding="utf-8")
    (git_repo / "café.py").write_text("y = 2\n", encoding="utf-8")
    (git_repo / "staged.py").write_text("z = 3\n", encoding="utf-8")
    git(git_repo, "add", "staged.py")
    assert _changes(git_repo).changes_since("HEAD") == (
        FileChange(path="README.md", added=2, deleted=1),
        FileChange(path="café.py", untracked=True),
        FileChange(path="src/new.py", untracked=True),
        FileChange(path="staged.py", added=1),
    )


def test_deleted_and_renamed_files_are_visible(git_repo: Path) -> None:
    """Deletions count their removed lines; renames show as delete + add."""
    git(git_repo, "mv", "README.md", "DOCS.md")
    assert _changes(git_repo).changes_since("HEAD") == (
        FileChange(path="DOCS.md", added=1),
        FileChange(path="README.md", deleted=1),
    )


@pytest.mark.skipif(sys.platform == "win32", reason="Windows forbids tabs/newlines in names")
def test_paths_with_tabs_and_newlines_survive(git_repo: Path) -> None:
    """NUL framing keeps awkward file names intact for tracked and untracked files."""
    (git_repo / "tab\tname.py").write_text("a = 1\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    (git_repo / "new\nline.py").write_text("b = 2\n", encoding="utf-8")
    assert _paths(git_repo) == ("new\nline.py", "tab\tname.py")


def test_subdirectory_root_reports_root_relative_paths(git_repo: Path) -> None:
    """In a monorepo package, paths are relative to that package and siblings are ignored."""
    (git_repo / "pkg").mkdir()
    (git_repo / "pkg" / "a.py").write_text("a = 1\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "pkg")
    (git_repo / "pkg" / "a.py").write_text("a = 2\n", encoding="utf-8")
    (git_repo / "pkg" / "b.py").write_text("b = 1\n", encoding="utf-8")
    (git_repo / "README.md").write_text("sibling edit\n", encoding="utf-8")
    assert _paths(git_repo / "pkg") == ("a.py", "b.py")


def test_committed_work_is_visible_against_older_base(git_repo: Path) -> None:
    """Work committed after the base is still visible; against HEAD it is not."""
    base = git(git_repo, "rev-parse", "HEAD").strip()
    (git_repo / "feature.py").write_text("f = 1\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "feature")
    assert _paths(git_repo, base) == ("feature.py",)
    assert _paths(git_repo) == ()


def test_gitignored_files_are_excluded(git_repo: Path) -> None:
    """Ignored files never count as changes."""
    (git_repo / ".gitignore").write_text("*.log\n", encoding="utf-8")
    (git_repo / "debug.log").write_text("noise\n", encoding="utf-8")
    assert _paths(git_repo) == (".gitignore",)


def test_resolve_commit_returns_full_sha(git_repo: Path) -> None:
    """HEAD and branch names resolve to the same 40-character sha that git reports."""
    sha = git(git_repo, "rev-parse", "HEAD").strip()
    assert _changes(git_repo).resolve_commit("HEAD") == sha
    assert _changes(git_repo).resolve_commit("main") == sha
    assert len(sha) == 40
