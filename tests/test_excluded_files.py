"""Files that only the repository's private settings hide from git are reported as changes."""

from pathlib import Path

import pytest

from specguard.domain.results import FileChange
from tests.cli_helpers import INTENT, run_cli
from tests.conftest import change_set, git

INFO = ".git/info/exclude"


def _untracked(root: Path) -> dict[str, str]:
    """Return every untracked file specguard reports, with what hides it."""
    changes = change_set(root).changes_since("HEAD")
    assert all(change.untracked for change in changes)
    return {change.path: change.hidden_by for change in changes}


@pytest.fixture
def user_config(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point git and specguard at an empty directory of user configuration."""
    config = tmp_path_factory.mktemp("config")
    (config / "git").mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    (config / "gitconfig").touch()
    return config


@pytest.fixture
def project(user_config: Path, git_repo: Path) -> Path:
    """Provide a repository with two new files, seen.py and pytest.ini.

    user_config comes first: the baseline is then committed under the settings the test
    reads it with, which on Windows decide the line endings.
    """
    assert user_config.is_dir()
    for name in ("seen.py", "pytest.ini"):
        (git_repo / name).write_text("x = 1\n", encoding="utf-8", newline="\n")
    return git_repo


def test_a_file_named_in_info_exclude_is_reported_with_the_reason(project: Path) -> None:
    """Git does not list it; specguard does, once, and says why nobody else sees it."""
    (project / INFO).write_text("pytest.ini\n", encoding="utf-8", newline="\n")
    assert git(project, "ls-files", "--others", "--exclude-standard") == "seen.py\n"
    assert _untracked(project) == {"pytest.ini": INFO, "seen.py": ""}


def test_an_excludes_file_set_in_the_repository_hides_nothing(project: Path) -> None:
    """It could be either of the two places then, and the finding says so."""
    (project / ".git" / "mine").write_text("*.ini\n", encoding="utf-8", newline="\n")
    git(project, "config", "core.excludesFile", (project / ".git" / "mine").as_posix())
    either = f"{INFO} or core.excludesFile in .git/config"
    assert _untracked(project) == {"pytest.ini": either, "seen.py": ""}


@pytest.mark.parametrize("named", [True, False], ids=["configured", "default location"])
def test_the_users_own_excludes_are_honoured(project: Path, user_config: Path, named: bool) -> None:
    """Files a developer ignores everywhere are no change; the repository's exclude still is one."""
    excludes = user_config / ("mine" if named else "git/ignore")
    excludes.write_text("*.ini\n", encoding="utf-8", newline="\n")
    if named:
        git(project, "config", "--global", "core.excludesFile", excludes.as_posix())
    (project / INFO).write_text("seen.py\n", encoding="utf-8", newline="\n")
    assert _untracked(project) == {"seen.py": INFO}


def test_without_xdg_config_home_the_default_lies_in_the_home_directory(
    project: Path, user_config: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git reads ~/.config/git/ignore then."""
    (user_config / ".config" / "git").mkdir(parents=True)
    (user_config / ".config" / "git" / "ignore").write_text(
        "*.ini\n", encoding="utf-8", newline="\n"
    )
    (project / INFO).write_text("seen.py\n", encoding="utf-8", newline="\n")
    monkeypatch.delenv("XDG_CONFIG_HOME")
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(user_config))
    assert _untracked(project) == {"seen.py": INFO}


def test_a_dropped_file_that_is_excluded_too_is_still_measured(project: Path) -> None:
    """`git rm --cached` plus an exclude leaves one edit, not a deletion."""
    git(project, "rm", "-q", "--cached", "README.md")
    (project / "README.md").write_text("baseline\nmore\n", encoding="utf-8", newline="\n")
    (project / INFO).write_text("*\n", encoding="utf-8", newline="\n")
    edited = FileChange(path="README.md", added=1)
    assert edited in change_set(project).changes_since("HEAD")


def test_init_still_accepts_a_tree_with_privately_excluded_files(project: Path) -> None:
    """A developer's own notes are nobody's leftovers; a file git lists still is."""
    (project / INFO).write_text("pytest.ini\n", encoding="utf-8", newline="\n")
    init = ("init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", "git --version")
    code, out = run_cli(project, *init)
    assert (code, "counted as this spec's work: seen.py." in out) == (2, True)
    (project / "seen.py").unlink()
    assert run_cli(project, *init)[0] == 0
