"""Filters that a repository defines for itself are not run; the user's own ones are."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import FileChange
from tests.conftest import change_set, git

# Stands in for git-lfs: what git stores is not what is on disk.
STORES_UPPER_CASE = "tr a-z A-Z"
PRINTS_THE_BASELINE = "echo baseline"


@pytest.fixture
def user_config(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Give git an empty user configuration that a test may write to."""
    config = tmp_path_factory.mktemp("user") / "gitconfig"
    config.touch()
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def _attach(root: Path, pattern: str, name: str = "up") -> None:
    """Send the files matching pattern through the filter called name."""
    (root / ".git" / "info" / "attributes").write_text(
        f"{pattern} filter={name}\n", encoding="utf-8", newline="\n"
    )


def _changes(root: Path) -> tuple[FileChange, ...]:
    """Return the changes since HEAD."""
    return change_set(root).changes_since("HEAD")


@pytest.fixture
def filtered(user_config: None, git_repo: Path) -> Path:
    """Provide a repository whose data.txt went through a filter of the user on its way in."""
    git(git_repo, "config", "--global", "filter.up.clean", STORES_UPPER_CASE)
    git(git_repo, "config", "--global", "filter.up.required", "true")
    _attach(git_repo, "*.txt")
    (git_repo / "data.txt").write_text("data\n", encoding="utf-8", newline="\n")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "data")
    assert git(git_repo, "show", "HEAD:data.txt") == "DATA\n"
    (git_repo / "data.txt").touch()
    return git_repo


def test_a_filter_of_the_user_keeps_working(filtered: Path) -> None:
    """An unchanged file is no change, flagged or not, and an edited one is measured."""
    assert _changes(filtered) == ()
    git(filtered, "update-index", "--assume-unchanged", "data.txt")
    assert _changes(filtered) == ()
    git(filtered, "update-index", "--no-assume-unchanged", "data.txt")
    (filtered / "data.txt").write_text("data\nmore\n", encoding="utf-8", newline="\n")
    assert _changes(filtered) == (FileChange(path="data.txt", added=1),)


def test_the_repository_cannot_replace_a_filter_of_the_user(filtered: Path) -> None:
    """With `git lfs install --local` beside the user's own, the user's definition is run."""
    git(filtered, "config", "filter.up.clean", "echo DATA")
    git(filtered, "config", "filter.up.comment", "a setting git does not know")
    (filtered / "data.txt").write_text("edited\n", encoding="utf-8", newline="\n")
    assert git(filtered, "diff", "--name-only") == ""
    assert _changes(filtered) == (FileChange(path="data.txt", added=1, deleted=1),)


@pytest.mark.parametrize("setting", ["clean", "process"])
def test_a_filter_only_the_repository_defines_is_not_run(filtered: Path, setting: str) -> None:
    """The unchanged file cannot be told from a changed one, so it is reported with the reason."""
    git(filtered, "config", "--global", "--remove-section", "filter.up")
    git(filtered, "config", f"filter.up.{setting}", f"touch ran; {STORES_UPPER_CASE}")
    git(filtered, "config", "filter.up.required", "true")
    assert _changes(filtered) == (
        FileChange(path="data.txt", added=1, deleted=1, unrun_filter="up"),
    )
    assert not (filtered / "ran").exists()


@pytest.mark.usefixtures("user_config")
def test_an_edit_that_a_print_only_filter_hides_is_found(git_repo: Path) -> None:
    """A filter in an included file counts too; new and deleted files need no such remark."""
    (git_repo / ".git" / "more").write_text(
        f'[filter "up"]\nclean = {PRINTS_THE_BASELINE}\n', "utf-8"
    )
    git(git_repo, "config", "include.path", "more")
    _attach(git_repo, "*")
    (git_repo / "README.md").write_text("edited\n", encoding="utf-8", newline="\n")
    (git_repo / "new.txt").write_text("new\n", encoding="utf-8", newline="\n")
    assert git(git_repo, "diff", "--name-only") == ""
    edited = FileChange(path="README.md", added=1, deleted=1, unrun_filter="up")
    assert _changes(git_repo) == (edited, FileChange(path="new.txt", untracked=True))
    (git_repo / "README.md").unlink()
    assert _changes(git_repo)[0] == FileChange(path="README.md", deleted=1)


@pytest.mark.usefixtures("user_config")
def test_a_filter_with_a_name_that_cannot_be_overridden_is_refused(git_repo: Path) -> None:
    """`git -c` ends a name at the first '=', so the filter would run."""
    git(git_repo, "config", "filter.a=b.clean", PRINTS_THE_BASELINE)
    with pytest.raises(CommandExecutionError, match=r"named 'a=b'.+Remove it from \.git/config"):
        _changes(git_repo)
