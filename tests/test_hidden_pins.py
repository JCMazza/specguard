"""What an approval records of a hidden file: the file, or the whole folder hidden with it."""

import sys
from pathlib import Path

import pytest

from specguard.domain.models import LockedFile
from tests.conftest import change_set, git

INFO = ".git/info/exclude"


def _write(root: Path, name: str, text: str = "x\n") -> None:
    """Write a file, creating its directories."""
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(text, encoding="utf-8")


def _pins(root: Path) -> dict[str, LockedFile]:
    """Return the pin of each reported change that has one, by the path of the change."""
    changes = change_set(root).changes_since("HEAD")
    return {change.path: change.pin for change in changes if change.pin is not None}


def _pinned_as(root: Path) -> dict[str, str]:
    """Return the path each hidden change is recorded under."""
    return {path: pin.path for path, pin in _pins(root).items()}


def test_only_a_folder_that_is_excluded_as_a_whole_stands_for_its_files(git_repo: Path) -> None:
    """new/ holds nothing git shows today, yet a visible test may still be added to it."""
    _write(git_repo, "node_modules/a/package.json")
    _write(git_repo, "node_modules/b/lib/index.js")
    _write(git_repo, "new/deep/conftest.py")
    _write(git_repo, "seen.py")
    _write(git_repo, INFO, "node_modules/\nconftest.py\n")
    assert _pinned_as(git_repo) == {
        "node_modules/a/package.json": "node_modules/",
        "node_modules/b/lib/index.js": "node_modules/",
        "new/deep/conftest.py": "new/deep/conftest.py",
    }


def test_a_folder_that_holds_a_tracked_file_never_stands_for_its_files(git_repo: Path) -> None:
    """Otherwise a conftest.py hidden beside tracked tests would be covered by the folder."""
    _write(git_repo, "tests/test_a.py")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "test")
    _write(git_repo, "tests/conftest.py")
    _write(git_repo, INFO, "tests/\n")
    assert _pinned_as(git_repo) == {"tests/conftest.py": "tests/conftest.py"}


def test_cargo_configuration_is_pinned_by_itself(git_repo: Path) -> None:
    """It takes effect outside .cargo/, so the folder does not stand for it."""
    _write(git_repo, ".cargo/config.toml")
    _write(git_repo, ".cargo/notes.txt")
    _write(git_repo, INFO, ".cargo/\n")
    assert _pinned_as(git_repo) == {
        ".cargo/config.toml": ".cargo/config.toml",
        ".cargo/notes.txt": ".cargo/",
    }


def test_the_pin_of_a_file_follows_its_content_and_that_of_a_folder_does_not(
    git_repo: Path,
) -> None:
    """An edited conftest.py is another file; one more package in node_modules/ is nothing new."""
    _write(git_repo, INFO, "node_modules/\nconftest.py\n")
    _write(git_repo, "conftest.py")
    _write(git_repo, "node_modules/a.js")
    before = _pins(git_repo)
    _write(git_repo, "conftest.py", "collect_ignore = ['test_a.py']\n")
    _write(git_repo, "node_modules/a.js", "y\n")
    after = _pins(git_repo)
    assert before["conftest.py"] != after["conftest.py"]
    assert before["node_modules/a.js"] == after["node_modules/a.js"]


def test_a_project_in_a_subdirectory_names_its_folders_from_its_own_root(git_repo: Path) -> None:
    """Git answers for the paths it is asked about, not for the repository they lie in."""
    root = git_repo / "packages" / "web"
    _write(root, "node_modules/a.js")
    _write(git_repo, INFO, "node_modules/\n")
    assert _pinned_as(root) == {"node_modules/a.js": "node_modules/"}


@pytest.mark.skipif(sys.platform == "win32", reason="Windows allows no quote in a file name")
def test_a_folder_whose_name_git_quotes_is_pinned_file_by_file(git_repo: Path) -> None:
    """Non-ASCII names are understood; a quote is not, which costs only a longer list."""
    _write(git_repo, "Bücher/a.txt")
    _write(git_repo, 'odd"name/a.txt')
    _write(git_repo, INFO, "Bücher/\nodd*/\n")
    assert _pinned_as(git_repo) == {
        "Bücher/a.txt": "Bücher/",
        'odd"name/a.txt': 'odd"name/a.txt',
    }


def test_a_file_that_git_shows_has_no_pin(git_repo: Path) -> None:
    """Only a hidden file needs to be recognised later; any other one is plainly a change."""
    _write(git_repo, "seen.py")
    assert _pins(git_repo) == {}
