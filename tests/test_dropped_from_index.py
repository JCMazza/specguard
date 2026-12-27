"""Paths dropped from the index (`git rm --cached`) while their file stays on disk."""

from collections.abc import Callable
from pathlib import Path

import pytest

from specguard.domain.results import CommandResult, FileChange
from specguard.infrastructure.dropped_files import RAW, BaseEntry, base_entries
from specguard.infrastructure.git_changes import NUMSTAT, GitChangeSet
from specguard.infrastructure.git_cli import BUILT_IN_DIFF, git_argv
from tests.conftest import change_set, git
from tests.fake_runners import FakeCommandRunner, fake_git

BLOB, NONE = "b" * 40, "0" * 40
UNTRACKED = git_argv("ls-files", "-z", "--others", "--exclude-standard")
# The base's mode for a dropped path, then what became of the plain file on disk.
GONE, DIRECTORY = (Path.unlink,), (Path.unlink, Path.mkdir)
UNSURE = [("100755", ()), ("120000", ()), ("100644", GONE), ("100755", DIRECTORY)]


def _commit(root: Path, path: str, text: str) -> None:
    """Commit one file with the given text."""
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", path)


def _dropped(root: Path, mode: str, names: list[str]) -> FakeCommandRunner:
    """Script a git for which the named files, created here, left the index unedited."""
    for name in names:
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_text("generated\n", encoding="utf-8")
    listings = {
        git_argv(*NUMSTAT, "HEAD", "--"): "".join(f"0\t1\t{name}\0" for name in names),
        UNTRACKED: "".join(f"{name}\0" for name in names),
        git_argv(*RAW, "HEAD", "--"): "".join(
            f":{mode} 000000 {BLOB} {NONE} D\0{name}\0" for name in names
        ),
        git_argv("hash-object", "--", *names): f"{BLOB}\n" * len(names),
    }
    results = {argv: CommandResult(exit_code=0, stdout=out) for argv, out in listings.items()}
    return fake_git(root, results)


def test_dropped_but_unchanged_file_is_not_a_change(git_repo: Path) -> None:
    """Git lists it as deleted and as untracked at once; content equal to the base is neither."""
    git(git_repo, "rm", "-q", "--cached", "README.md")
    assert git(git_repo, "diff", "--numstat", "HEAD") == "0\t1\tREADME.md\n"
    assert git(git_repo, "ls-files", "--others") == "README.md\n"
    assert change_set(git_repo).changes_since("HEAD") == ()


def test_dropped_and_edited_file_is_reported_once_with_its_real_counts(git_repo: Path) -> None:
    """One record, counted against the base copy: not a deletion plus a whole new file."""
    _commit(git_repo, "tests/test_login.py", "one\ntwo\nthree\n")
    git(git_repo, "rm", "-q", "--cached", "tests/test_login.py")
    (git_repo / "tests" / "test_login.py").write_text("one\n2\nthree\nfour\n", encoding="utf-8")
    edited = FileChange(path="tests/test_login.py", added=2, deleted=1)
    assert change_set(git_repo).changes_since("HEAD") == (edited,)


def test_dropped_file_keeps_a_root_relative_path_in_a_subdirectory_root(git_repo: Path) -> None:
    """In a monorepo package the record is named like every other path: relative to the package."""
    _commit(git_repo, "pkg/a.py", "a = 1\n")
    git(git_repo, "rm", "-q", "--cached", "pkg/a.py")
    (git_repo / "pkg" / "a.py").write_text("a = 2\n", encoding="utf-8")
    edited = FileChange(path="a.py", added=1, deleted=1)
    assert change_set(git_repo / "pkg").changes_since("HEAD") == (edited,)


def test_dropped_and_deleted_file_is_a_plain_deletion(git_repo: Path) -> None:
    """With the file gone from disk too, only git's deletion record remains."""
    git(git_repo, "rm", "-q", "--cached", "README.md")
    (git_repo / "README.md").unlink()
    assert change_set(git_repo).changes_since("HEAD") == (FileChange(path="README.md", deleted=1),)


def test_only_the_edited_file_of_a_dropped_directory_is_reported(git_repo: Path) -> None:
    """Dropping a directory changes nothing by itself; an edit inside it is one change."""
    for number in range(5):
        _commit(git_repo, f"gen/f{number}.txt", f"line {number}\n")
    git(git_repo, "rm", "-r", "-q", "--cached", "gen")
    (git_repo / "gen" / "f3.txt").write_text("edited\n", encoding="utf-8")
    edited = FileChange(path="gen/f3.txt", added=1, deleted=1)
    assert change_set(git_repo).changes_since("HEAD") == (edited,)


def test_raw_diff_records_carry_the_base_mode_and_blob() -> None:
    """Each header is followed by its path, which may hold any character but NUL."""
    raw = f":100644 000000 {BLOB} {NONE} D\0gen/a.txt\0:100755 100644 {BLOB} {NONE} M\0tab\tname\0"
    link = BaseEntry(path="tab\tname", mode="100755", object_id=BLOB)
    assert base_entries(raw) == [BaseEntry(path="gen/a.txt", mode="100644", object_id=BLOB), link]
    assert base_entries("") == []


def test_unchanged_dropped_files_do_not_cost_a_git_process_each(tmp_path: Path) -> None:
    """1,000 dropped, untouched files are recognised by one diff and one hash-object call."""
    runner = _dropped(tmp_path, "100644", [f"gen/f{number:04}.txt" for number in range(1000)])
    assert GitChangeSet(runner, tmp_path).changes_since("HEAD") == ()
    subcommands = [argv[len(git_argv())] for argv, _ in runner.calls]
    assert subcommands[-3:] == ["diff", "hash-object", "ls-files"]
    assert (subcommands.count("diff"), subcommands.count("hash-object")) == (2, 1)


@pytest.mark.parametrize(("mode", "changes"), UNSURE)
def test_dropped_path_that_is_not_surely_unchanged_is_measured_by_git(
    tmp_path: Path, mode: str, changes: tuple[Callable[[Path], None], ...]
) -> None:
    """Another executable bit, a link at the base, no file or no plain file left: git decides."""
    runner = _dropped(tmp_path, mode, ["run.sh"])
    for change in changes:
        change(tmp_path / "run.sh")
    counts = ("diff", *BUILT_IN_DIFF, "--numstat", "-z", "--no-renames")
    measure = git_argv(*counts, "HEAD:./run.sh", "--", "run.sh")
    runner.results[measure] = CommandResult(exit_code=0, stdout="0\t0\trun.sh\0")
    assert GitChangeSet(runner, tmp_path).changes_since("HEAD") == (FileChange(path="run.sh"),)
    assert [argv for argv, _ in runner.calls if "hash-object" in argv] == []
