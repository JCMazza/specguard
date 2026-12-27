"""Edits and deletions hidden from `git diff` by skip-worktree / assume-unchanged flags."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import CommandResult, FileChange
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.git_cli import git_argv
from specguard.infrastructure.hidden_changes import FlaggedEntry, flagged_entries
from tests.conftest import change_set, git
from tests.fake_runners import fake_git

FLAGS = ["--skip-worktree", "--assume-unchanged"]
LOCKED = "login.locked.test.py"
FLAGGED = git_argv("ls-files", "-v", "-s", "-z")
BLOB = "b" * 40
SPARSE = git_argv("config", "--type=bool", "core.sparseCheckout")


def _paths(root: Path, base: str = "HEAD") -> list[str]:
    """Return the paths reported as changed since base, computed with real git."""
    return [change.path for change in change_set(root).changes_since(base)]


def _commit(root: Path, *names: str) -> None:
    """Commit each named file (parents created) with one line of content."""
    for name in names:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("assert True\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "files")


def test_parse_ls_files_flags() -> None:
    """'S' and 's' are skip-worktree, other lowercase tags assume-unchanged; the rest unflagged."""
    tags = {"a.py": "H", "b.py": "S", "tab\tname": "h", "d": "s", "e.py": "M"}
    listing = "".join(f"{tag} 100644 {BLOB} 0\t{path}\0" for path, tag in tags.items())
    gitlink = f"h 160000 {BLOB} 0\tvendor/lib\0"
    assert flagged_entries(listing + gitlink) == [
        FlaggedEntry(path="b.py", skip_worktree=True, mode="100644", object_id=BLOB),
        FlaggedEntry(path="tab\tname", skip_worktree=False, mode="100644", object_id=BLOB),
        FlaggedEntry(path="d", skip_worktree=True, mode="100644", object_id=BLOB),
        FlaggedEntry(path="vendor/lib", skip_worktree=False, mode="160000", object_id=BLOB),
    ]


@pytest.mark.parametrize("flag", FLAGS)
def test_flagged_edit_or_deletion_is_reported(git_repo: Path, flag: str) -> None:
    """Editing or deleting a flagged file is invisible to git diff, yet reported."""
    _commit(git_repo, LOCKED, "gone.locked.test.py")
    git(git_repo, "update-index", flag, LOCKED, "gone.locked.test.py")
    (git_repo / LOCKED).write_text("assert True  # weakened\n", encoding="utf-8")
    (git_repo / "gone.locked.test.py").unlink()
    assert git(git_repo, "diff", "--name-only") == ""
    assert change_set(git_repo).changes_since("HEAD") == (
        FileChange(path="gone.locked.test.py"),
        FileChange(path=LOCKED),
    )


def test_flagged_file_replaced_by_a_directory_is_reported(git_repo: Path) -> None:
    """A flagged path that can no longer be hashed cannot be shown to be unchanged."""
    _commit(git_repo, LOCKED)
    git(git_repo, "update-index", "--skip-worktree", LOCKED)
    (git_repo / LOCKED).unlink()
    (git_repo / LOCKED).mkdir()
    assert _paths(git_repo) == [LOCKED]


def test_flags_alone_are_not_changes(git_repo: Path) -> None:
    """A flagged file whose content still matches the base is not reported."""
    _commit(git_repo, LOCKED)
    git(git_repo, "update-index", "--skip-worktree", LOCKED)
    assert _paths(git_repo) == []


def test_flagged_file_added_after_base_is_reported(git_repo: Path) -> None:
    """A flagged file that did not exist at the base commit counts as changed."""
    base = git(git_repo, "rev-parse", "HEAD").strip()
    _commit(git_repo, LOCKED)
    git(git_repo, "update-index", "--assume-unchanged", LOCKED)
    assert _paths(git_repo, base) == [LOCKED]


def test_sparse_checkout_exempts_only_the_files_it_left_out(git_repo: Path) -> None:
    """Files outside the sparse patterns are not deletions; other missing files still are."""
    _commit(git_repo, "src/a.py", "src/b.py", "docs/guide.md", "docs/x.locked.test.py")
    git(git_repo, "sparse-checkout", "set", "src")
    assert not (git_repo / "docs").exists()
    assert _paths(git_repo) == []
    git(git_repo, "update-index", "--assume-unchanged", "src/a.py")
    (git_repo / "src" / "a.py").unlink()
    (git_repo / "docs" / "guide.md").mkdir(parents=True)
    assert _paths(git_repo) == ["docs/guide.md", "src/a.py"]


def test_files_left_out_by_a_sparse_checkout_start_no_git_process(tmp_path: Path) -> None:
    """Presence is checked in-process: 2,000 excluded files cost one config lookup, not 2,000."""
    listing = "".join(f"S 100644 {BLOB} 0\tpkg/module_{number}.py\0" for number in range(2000))
    sparse = CommandResult(exit_code=0, stdout="true\n")
    runner = fake_git(
        tmp_path, {FLAGGED: CommandResult(exit_code=0, stdout=listing), SPARSE: sparse}
    )
    assert GitChangeSet(runner, tmp_path).changes_since("HEAD") == ()
    subcommands = [argv[len(git_argv())] for argv, _ in runner.calls]
    assert subcommands == ["rev-parse", "rev-parse", "diff", "ls-files", "ls-files", "config"]


def test_a_failed_lookup_is_an_error_not_an_unchanged_file(tmp_path: Path) -> None:
    """If git cannot say whether sparse checkout is on, nothing is silently exempted."""
    flagged = CommandResult(exit_code=0, stdout=f"S 100644 {BLOB} 0\tleft-out.py\0")
    broken = CommandResult(exit_code=128, stderr="fatal: bad boolean config value\n")
    runner = fake_git(tmp_path, {FLAGGED: flagged, SPARSE: broken})
    with pytest.raises(CommandExecutionError, match="git config failed: fatal: bad boolean"):
        GitChangeSet(runner, tmp_path).changes_since("HEAD")
