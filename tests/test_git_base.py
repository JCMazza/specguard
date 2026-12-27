"""GitBaseReader against real git, and how it reads git's failures."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import CommandResult
from specguard.infrastructure.git_base import GitBaseReader
from specguard.infrastructure.git_cli import git_argv
from tests.conftest import git, git_runner
from tests.fake_runners import FakeCommandRunner

BLOB = git_argv("cat-file", "blob", "HEAD:./a.py")


def test_reads_a_file_as_the_commit_holds_it_from_a_subdirectory_root(git_repo: Path) -> None:
    """The working copy is not looked at; the text is read as a working file would be."""
    package = git_repo / "pkg"
    package.mkdir()
    (package / "café.py").write_bytes("\ufeffx = 'é'\r\ny = 2\n".encode())
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "pkg")
    (package / "café.py").write_text("changed\n", encoding="utf-8")
    reader = GitBaseReader(git_runner(package))
    assert reader.read_at("HEAD", "café.py") == "x = 'é'\ny = 2\n"
    assert reader.read_at("HEAD", "README.md") is None


def test_a_large_file_is_read_whole(git_repo: Path) -> None:
    """Half a file would look like an edit of the other half."""
    text = "x = 1\n" * 200_000
    (git_repo / "big.py").write_text(text, encoding="utf-8", newline="\n")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "big")
    assert GitBaseReader(git_runner(git_repo)).read_at("HEAD", "big.py") == text


def test_a_git_that_does_not_answer_is_not_a_missing_file() -> None:
    """Taken for a new file, whatever changed in it would pass as work."""
    slow = FakeCommandRunner({BLOB: CommandResult(exit_code=124, timed_out=True)})
    with pytest.raises(CommandExecutionError, match="git cat-file failed: timed out"):
        GitBaseReader(slow).read_at("HEAD", "a.py")
