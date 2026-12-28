"""Shared fixtures and helpers: temporary git repositories, an isolated per-user state.

Also why a symlink test may skip.
"""

import os
import subprocess
from pathlib import Path

import pytest

from specguard.adapters.cli_support import HEADLESS_APPROVAL_ENV
from specguard.adapters.wiring import state_dir
from specguard.infrastructure.environment import child_environment
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.state_location import STATE_DIR_ENV
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from specguard.infrastructure.user_state import UserStateStore
from specguard.services.approval_service import ApprovalService
from specguard.services.spec_service import SpecService
from tests.fake_runners import FakeChangeSet
from tests.fakes import FakeLockedFiles

# One reason for every test that needs symlinks, so a skip always says how to stop skipping.
NO_SYMLINKS = (
    "this account cannot create symlinks (on Windows, enable Developer Mode); "
    "the symlink branch of ProjectFiles.resolve stays uncovered, so the coverage gate fails"
)


def git(cwd: Path, *args: str) -> str:
    """Run a git command in cwd, failing the test on error, and return stdout.

    The variables a git hook exports are dropped, as specguard drops them, so a suite
    started from a hook works on its temporary repositories and never on the caller's.
    """
    argv, env = ["git", *args], child_environment(os.environ)
    proc = subprocess.run(argv, cwd=cwd, env=env, check=True, capture_output=True, text=True)
    return proc.stdout


def init_repo(path: Path, *, commit: bool) -> Path:
    """Initialise a repo with a local identity; optionally create a baseline commit."""
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "test@example.com")
    git(path, "config", "user.name", "specguard-tests")
    git(path, "config", "commit.gpgsign", "false")
    if commit:
        (path / "README.md").write_text("baseline\n", encoding="utf-8", newline="\n")
        git(path, "add", "-A")
        git(path, "commit", "-q", "-m", "baseline")
    return path


def git_runner(root: Path) -> SubprocessRunner:
    """Build the runner production gives git: whole output, no inherited repository location."""
    return SubprocessRunner(root, max_output_bytes=None, env=child_environment(os.environ))


def change_set(root: Path) -> GitChangeSet:
    """Build a GitChangeSet on real git, wired as in production."""
    return GitChangeSet(git_runner(root), root)


def disk_spec_service(root: Path) -> tuple[SpecService, UserStateStore]:
    """Build a SpecService on the real repository and state store for root, with a fake VCS."""
    store = UserStateStore(state_dir(), root)
    return SpecService(FsSpecRepository(root), store, FakeChangeSet()), store


def disk_approvals(root: Path) -> ApprovalService:
    """Build an ApprovalService on the same repository and state store as disk_spec_service.

    The version control is a fake and no file is locked.
    """
    repo, store = FsSpecRepository(root), UserStateStore(state_dir(), root)
    return ApprovalService(repo, store, FakeChangeSet(), FakeLockedFiles(), log=repo)


@pytest.fixture(autouse=True)
def user_state_dir(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Point $SPECGUARD_STATE_DIR at a directory of this test's own, outside any project.

    Autouse, so no test reads or writes the state of the person running the suite, or
    takes the headless-approval override from their shell: a test that needs a person
    passes it itself.
    """
    directory = tmp_path_factory.mktemp("user-state")
    monkeypatch.setenv(STATE_DIR_ENV, str(directory))
    monkeypatch.delenv(HEADLESS_APPROVAL_ENV, raising=False)
    return directory


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    """Provide a git repo whose HEAD resolves, because it has an initial commit."""
    return init_repo(tmp_path, commit=True)


@pytest.fixture
def empty_git_repo(tmp_path: Path) -> Path:
    """Provide a git repo with no commits, so HEAD does not resolve."""
    return init_repo(tmp_path, commit=False)
