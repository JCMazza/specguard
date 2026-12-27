"""Shared fixtures: real temporary git repositories, with and without an initial commit."""

import subprocess
from pathlib import Path

import pytest

from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.subprocess_runner import SubprocessRunner


def git(cwd: Path, *args: str) -> str:
    """Run a git command in cwd, failing the test on error, and return stdout."""
    proc = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return proc.stdout


def init_repo(path: Path, *, commit: bool) -> Path:
    """Initialise a repo with a local identity; optionally create a baseline commit."""
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "test@example.com")
    git(path, "config", "user.name", "specguard-tests")
    git(path, "config", "commit.gpgsign", "false")
    if commit:
        (path / "README.md").write_text("baseline\n", encoding="utf-8")
        git(path, "add", "-A")
        git(path, "commit", "-q", "-m", "baseline")
    return path


def change_set(root: Path) -> GitChangeSet:
    """Build a GitChangeSet on real git, wired as in production: output arrives whole."""
    return GitChangeSet(SubprocessRunner(root, max_output_bytes=None), root)


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    """Provide a git repo whose HEAD resolves, because it has an initial commit."""
    return init_repo(tmp_path, commit=True)


@pytest.fixture
def empty_git_repo(tmp_path: Path) -> Path:
    """Provide a git repo with no commits, so HEAD does not resolve."""
    return init_repo(tmp_path, commit=False)
