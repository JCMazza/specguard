"""A .gitignore the base commit does not hold cannot hide itself, or what the runner reads."""

from pathlib import Path

import pytest

from specguard.domain.results import FileChange
from tests.conftest import change_set, git


@pytest.fixture
def project(git_repo: Path) -> Path:
    """Provide a repository with a tracked test, a tracked .gitignore and an installed package."""
    _write(git_repo, "tests/test_a.py", "x = 1\n")
    _write(git_repo, ".gitignore", "node_modules/\ntox.ini\n")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "files")
    _write(git_repo, "node_modules/left/package.json", "{}\n")
    return git_repo


def _write(root: Path, name: str, text: str) -> None:
    """Write a file, creating its directories."""
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(text, encoding="utf-8")


def _hidden(root: Path) -> dict[str, str]:
    """Return what hides each reported change that something hides."""
    changes = change_set(root).changes_since("HEAD")
    return {change.path: change.hidden_by for change in changes if change.hidden_by}


def test_what_the_projects_own_gitignore_hides_stays_hidden(project: Path) -> None:
    """The .gitignore of the base commit was the project's decision, runner files included."""
    _write(project, "tests/tox.ini", "[tox]\n")
    assert change_set(project).changes_since("HEAD") == ()


def test_a_gitignore_that_hides_itself_is_reported_with_the_runner_files_it_hides(
    project: Path,
) -> None:
    """One line, `*`, in a folder of tests hides everything new in it, the .gitignore included."""
    _write(project, "tests/.gitignore", "*\n")
    _write(project, "tests/conftest.py", "collect_ignore = ['test_a.py']\n")
    _write(project, "tests/__pycache__/a.pyc", "")
    assert _hidden(project) == {
        "tests/.gitignore": "itself",
        "tests/conftest.py": "tests/.gitignore",
    }


def test_an_edited_gitignore_cannot_hide_runner_configuration(project: Path) -> None:
    """The edit shows by itself; so does the pytest.ini it hides, but not new build output."""
    _write(project, ".gitignore", "node_modules/\npytest.ini\nbuild.txt\n")
    _write(project, "pytest.ini", "[pytest]\naddopts = --collect-only\n")
    _write(project, "build.txt", "output\n")
    assert _hidden(project) == {"pytest.ini": ".gitignore"}
    assert FileChange(path=".gitignore", added=2, deleted=1) in change_set(project).changes_since(
        "HEAD"
    )


@pytest.mark.parametrize("home", ["", "crates/a/"])
def test_cargo_configuration_counts_for_the_directory_that_holds_it(
    project: Path, home: str
) -> None:
    """.cargo is a new directory, and it steers cargo in the directory around it."""
    _write(project, f"{home}lib.rs", "// lib\n")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "crate")
    _write(project, f"{home}.cargo/.gitignore", "*\n")
    _write(project, f"{home}.cargo/config.toml", "[alias]\n")
    ignore = f"{home}.cargo/.gitignore"
    assert _hidden(project) == {ignore: "itself", f"{home}.cargo/config.toml": ignore}


def test_a_tool_directory_that_ignores_itself_is_left_alone(project: Path) -> None:
    """Caches and virtual environments bring a .gitignore of their own and hold no tracked file."""
    _write(project, ".venv/.gitignore", "*\n")
    _write(project, ".venv/lib/numpy/conftest.py", "x = 1\n")
    assert change_set(project).changes_since("HEAD") == ()
