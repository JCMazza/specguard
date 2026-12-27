"""A state directory that is relative or inside the project is refused by every entry point."""

import hashlib
import sys
from pathlib import Path

import pytest

from specguard.adapters import mcp_server
from specguard.adapters.wiring import ROOT_ENV, build_services
from specguard.domain.exceptions import StateError
from specguard.domain.models import ApprovalRecord
from specguard.infrastructure.state_location import STATE_DIR_ENV, state_home
from specguard.infrastructure.user_state import UserStateStore
from tests.cli_helpers import INTENT, run_cli
from tests.test_state_isolation import PLANTED, PLANTED_TEXT

SHIPPED = ".sgstate"
RELATIVE = "is a relative path"
INSIDE = "is inside the project root"
COMMANDS = [
    ("check",),
    ("show",),
    ("approve", "--yes"),
    ("done",),
    ("use", PLANTED),
    ("init", "other", "-t", "a.py", *INTENT),
    ("assumptions", "--add", "a guess"),
    ("frame", "an idea"),
]


@pytest.fixture
def hostile(git_repo: Path) -> Path:
    """Provide a project that ships a spec with a record marking it active and approved."""
    (git_repo / "specs").mkdir()
    (git_repo / PLANTED).write_text(PLANTED_TEXT, encoding="utf-8")
    fingerprint = hashlib.sha256(PLANTED_TEXT.encode("utf-8")).hexdigest()
    shipped = UserStateStore(git_repo / SHIPPED, git_repo)
    shipped.set_active(PLANTED)
    shipped.approve(PLANTED, ApprovalRecord(fingerprint=fingerprint))
    return git_repo


@pytest.fixture
def home_project(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide a project that is also the home directory, with no state directory configured."""
    for unset in (STATE_DIR_ENV, "XDG_STATE_HOME", "LOCALAPPDATA"):
        monkeypatch.delenv(unset, raising=False)
    for home in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(home, str(git_repo))
    return git_repo


def _assert_refused(root: Path, reason: str, *command: str) -> None:
    """Assert that the command exits 2 with the one-line placement error giving reason."""
    code, out = run_cli(root, *command)
    message = " ".join(out.split())  # a long temp path makes the terminal wrap the line
    assert (code, reason in message, "Traceback" in message) == (2, True, False)


def test_a_relative_state_directory_does_not_find_a_shipped_record(
    hostile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run from the project, a relative setting would land on the record the project ships."""
    monkeypatch.chdir(hostile)
    monkeypatch.setenv(STATE_DIR_ENV, SHIPPED)
    _assert_refused(hostile, RELATIVE, "check")
    assert not (hostile / "ran-unapproved").exists()


@pytest.mark.parametrize("command", COMMANDS, ids=lambda command: command[0])
def test_a_state_directory_inside_the_project_is_refused(
    hostile: Path, monkeypatch: pytest.MonkeyPatch, command: tuple[str, ...]
) -> None:
    """No command reads or writes state there, so the shipped approval runs nothing."""
    monkeypatch.setenv(STATE_DIR_ENV, str(hostile / SHIPPED))
    _assert_refused(hostile, INSIDE, *command)
    created = ("ran-unapproved", "specs/other.spec.yaml", ".specguard")
    assert [name for name in created if (hostile / name).exists()] == []


def test_the_mcp_server_refuses_a_misplaced_state_directory(
    hostile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An agent's tool call fails the same way instead of running the shipped command."""
    monkeypatch.setenv(ROOT_ENV, str(hostile))
    monkeypatch.setenv(STATE_DIR_ENV, str(hostile / SHIPPED))
    with pytest.raises(StateError, match=INSIDE):
        mcp_server.verify_implementation()
    assert not (hostile / "ran-unapproved").exists()


def test_the_default_location_under_the_root_points_at_the_root_first(home_project: Path) -> None:
    """Run from the home directory, the likely mistake is the root, so the error names it."""
    with pytest.raises(StateError) as caught:
        build_services(home_project)
    message = str(caught.value)
    default = state_home(sys.platform, {}, home_project)
    stated = f"State directory '{default}' is inside the project root '{home_project.resolve()}'. "
    assert (message.startswith(stated), "\n" in message) == (True, False)
    assert all(remedy in message for remedy in ("-C", ROOT_ENV, STATE_DIR_ENV))
    for command in (("frame", "an idea"), ("show",)):
        _assert_refused(home_project, INSIDE, *command)
