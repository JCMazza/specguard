"""Blob ids of files on disk: many files per git process, and what one unreadable path costs."""

import stat
from pathlib import Path

import pytest

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import CommandResult
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.git_cli import GitCli, git_argv
from specguard.infrastructure.git_objects import batches, files_matching, lstat_mode
from tests.conftest import git, git_runner
from tests.fake_runners import FakeCommandRunner, fake_git

A, B, C = "a" * 40, "b" * 40, "c" * 40


def _hash(*paths: str) -> tuple[str, ...]:
    """Return the command line that hashes the given paths."""
    return git_argv("hash-object", "--", *paths)


def test_batches_fill_the_budget_and_never_drop_a_path() -> None:
    """A run ends where the next path would not fit; a path over budget still gets a run."""
    assert list(batches(["aa", "bb", "cc"], budget=6)) == [["aa", "bb"], ["cc"]]
    assert list(batches(["over-budget", "b"], budget=4)) == [["over-budget"], ["b"]]
    assert list(batches([])) == []


def test_lstat_mode_tells_what_is_at_a_path(tmp_path: Path) -> None:
    """A file and a directory have a mode; a missing path, or one below a file, has none."""
    (tmp_path / "file.txt").write_text("x\n", encoding="utf-8")
    assert stat.S_ISREG(lstat_mode(tmp_path / "file.txt") or 0)
    assert stat.S_ISDIR(lstat_mode(tmp_path) or 0)
    assert lstat_mode(tmp_path / "missing") is None
    assert lstat_mode(tmp_path / "file.txt" / "below") is None


def test_files_matching_compares_real_files_with_the_expected_blobs(git_repo: Path) -> None:
    """Only a file with the expected content matches; a directory matches nothing, hides nothing."""
    baseline = git(git_repo, "rev-parse", "HEAD:README.md").strip()
    (git_repo / "a-copy.md").write_text("baseline\n", encoding="utf-8")
    (git_repo / "b-directory").mkdir()
    (git_repo / "c-edited.md").write_text("edited\n", encoding="utf-8")
    (git_repo / "d-copy.md").write_text("baseline\n", encoding="utf-8")
    names = ["README.md", "a-copy.md", "b-directory", "c-edited.md", "d-copy.md", "e-missing"]
    matching = files_matching(GitCli(git_runner(git_repo)), dict.fromkeys(names, baseline))
    assert matching == {"README.md", "a-copy.md", "d-copy.md"}


def test_git_is_restarted_after_the_path_it_stopped_at() -> None:
    """Git prints the ids before a path it cannot hash; only the paths after it run again."""
    stopped = CommandResult(exit_code=128, stdout=f"{A}\n", stderr="fatal: Unable to hash b\n")
    rest = CommandResult(exit_code=0, stdout=f"{C}\n")
    runner = FakeCommandRunner({_hash("a", "b", "c"): stopped, _hash("c"): rest})
    assert files_matching(GitCli(runner), {"a": A, "b": B, "c": C}) == {"a", "c"}
    assert [argv for argv, _ in runner.calls] == [_hash("a", "b", "c"), _hash("c")]


@pytest.mark.parametrize(
    ("failure", "detail"),
    [
        (CommandResult(exit_code=124, timed_out=True), "timed out"),
        (CommandResult(exit_code=127, stderr="cannot execute git: too long"), "cannot execute"),
    ],
)
def test_hashing_that_git_did_not_carry_out_is_an_error(
    failure: CommandResult, detail: str
) -> None:
    """A timeout or a git that did not start says nothing about any file."""
    runner = FakeCommandRunner({_hash("a", "b"): failure})
    with pytest.raises(CommandExecutionError, match=f"git hash-object failed: {detail}"):
        files_matching(GitCli(runner), {"a": A, "b": B})
    assert len(runner.calls) == 1


def test_present_flagged_files_are_hashed_by_one_git_process(tmp_path: Path) -> None:
    """500 flagged files that exist cost one hash-object call, and none of them is a change.

    They are hashed last, after the listings that every query makes.
    """
    names = [f"module_{number:03}.py" for number in range(500)]
    for name in names:
        (tmp_path / name).write_text("x = 1\n", encoding="utf-8")
    listing = "".join(f"h 100644 {A} 0\t{name}\0" for name in names)
    results = {
        git_argv("ls-files", "-v", "-s", "-z"): CommandResult(exit_code=0, stdout=listing),
        _hash(*names): CommandResult(exit_code=0, stdout=f"{A}\n" * 500),
    }
    runner = fake_git(tmp_path, results)
    assert GitChangeSet(runner, tmp_path).changes_since("HEAD") == ()
    subcommands = [argv[len(git_argv())] for argv, _ in runner.calls]
    assert subcommands[-2:] == ["ls-files", "hash-object"]
    assert "hash-object" not in subcommands[:-1]
