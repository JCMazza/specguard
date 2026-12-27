"""GitBaseReader against real git, and the size it refuses to compare."""

from pathlib import Path

import pytest

from specguard.domain.results import CommandResult
from specguard.infrastructure.git_base import GitBaseReader
from specguard.infrastructure.git_cli import git_argv
from specguard.infrastructure.subprocess_runner import MAX_OUTPUT_BYTES, SubprocessRunner
from tests.conftest import git
from tests.fake_runners import FakeCommandRunner

SIZE = git_argv("cat-file", "-s", "HEAD:./a.py")
BLOB = git_argv("cat-file", "blob", "HEAD:./a.py")


def test_reads_a_file_as_the_commit_holds_it_from_a_subdirectory_root(git_repo: Path) -> None:
    """The working copy is not looked at, and a byte-order mark is dropped."""
    package = git_repo / "pkg"
    package.mkdir()
    (package / "café.py").write_text("\ufeffx = 'é'\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "pkg")
    (package / "café.py").write_text("changed\n", encoding="utf-8")
    reader = GitBaseReader(SubprocessRunner(package))
    assert reader.read_at("HEAD", "café.py") == "x = 'é'\n"
    assert reader.read_at("HEAD", "README.md") is None


@pytest.mark.parametrize(
    ("size", "blob", "text"),
    [
        (CommandResult(exit_code=0, stdout=f"{MAX_OUTPUT_BYTES}\n"), "x\n", "x\n"),
        (CommandResult(exit_code=0, stdout=f"{MAX_OUTPUT_BYTES + 1}\n"), "x\n", None),
        (CommandResult(exit_code=0, stdout="2\n"), None, None),
    ],
)
def test_a_file_the_runner_would_cut_or_git_cannot_give_is_not_compared(
    size: CommandResult, blob: str | None, text: str | None
) -> None:
    """Half a file would look like an edit of the other half."""
    content = CommandResult(exit_code=0 if blob else 128, stdout=blob or "")
    assert (
        GitBaseReader(FakeCommandRunner({SIZE: size, BLOB: content})).read_at("HEAD", "a.py")
        == text
    )
