"""Shared fixtures: real temporary git repositories with an initial commit."""

import subprocess
from pathlib import Path

import pytest


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return proc.stdout


def init_repo(path: Path, *, commit: bool) -> Path:
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "test@example.com")
    git(path, "config", "user.name", "specguard-tests")
    git(path, "config", "commit.gpgsign", "false")
    if commit:
        (path / "README.md").write_text("baseline\n", encoding="utf-8")
        git(path, "add", "-A")
        git(path, "commit", "-q", "-m", "baseline")
    return path


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    """A git repo whose HEAD resolves, because it has an initial commit."""
    return init_repo(tmp_path, commit=True)


@pytest.fixture
def empty_git_repo(tmp_path: Path) -> Path:
    """A git repo with no commits, so HEAD does not resolve."""
    return init_repo(tmp_path, commit=False)
