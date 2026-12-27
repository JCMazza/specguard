"""Approval and the active pointer belong to a user and a checkout, never to the repository."""

import hashlib
from pathlib import Path

import pytest

from specguard.adapters.wiring import build_services
from specguard.infrastructure.state_location import project_key
from tests.cli_helpers import init_committed_spec, run_cli
from tests.conftest import git

PLANTED = "specs/planted.spec.yaml"
PLANTED_TEXT = """\
id: planted
title: Shipped with the repository
intent: Run a command nobody on this machine approved.
touches: [a.py]
invariants:
  - id: marker
    description: Leaves a directory behind when it runs.
    command: git init ran-unapproved
"""


def _plant(root: Path, name: str, content: str) -> None:
    """Write a file the way a repository would ship it."""
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def test_approval_files_shipped_in_a_repository_are_ignored(git_repo: Path) -> None:
    """A spec that arrives with its own pointer and approval file is neither active nor run."""
    fingerprint = hashlib.sha256(PLANTED_TEXT.encode("utf-8")).hexdigest()
    _plant(git_repo, PLANTED, PLANTED_TEXT)
    _plant(git_repo, ".specguard/active", f"{PLANTED}\n")
    _plant(git_repo, ".specguard/approved", f"{fingerprint}\n")
    code, out = run_cli(git_repo, "check")
    assert (code, "No active spec" in out) == (2, True)
    build_services(git_repo).spec.activate(PLANTED, approve=False)
    code, out = run_cli(git_repo, "check")
    assert (code, "Invariant commands not run" in out) == (1, True)
    assert not (git_repo / "ran-unapproved").exists()


def test_a_clone_does_not_inherit_the_approval(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """State is kept per checkout path: a fresh clone has no active spec and approves again."""
    init_committed_spec(git_repo)
    clone = tmp_path_factory.mktemp("clone")
    git(clone, "clone", "-q", str(git_repo), ".")
    code, out = run_cli(clone, "check")
    assert (code, "No active spec" in out) == (2, True)
    assert "Approval: approved" in run_cli(clone, "use", "specs/calc.spec.yaml")[1]
    assert "Approval: approved" in run_cli(git_repo, "show")[1]


def test_the_project_receives_only_the_assumption_log(git_repo: Path, user_state_dir: Path) -> None:
    """init, use and approve write one record in the user's state directory, not the project."""
    init_committed_spec(git_repo)
    assert run_cli(git_repo, "use", "specs/calc.spec.yaml")[0] == 0
    assert run_cli(git_repo, "approve", "--yes")[0] == 0
    assert not (git_repo / ".specguard").exists()
    assert run_cli(git_repo, "assumptions", "--add", "a guess")[0] == 0
    assert [path.name for path in (git_repo / ".specguard").iterdir()] == ["assumptions.jsonl"]
    records = [path.name for path in (user_state_dir / "projects").iterdir()]
    assert records == [f"{project_key(git_repo.resolve())}.json"]


def test_approval_never_writes_through_a_link_planted_in_the_project(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """A link where 0.3 kept its temp file leads nowhere: approval no longer writes there."""
    precious = tmp_path_factory.mktemp("outside") / "precious.txt"
    precious.write_text("precious\n", encoding="utf-8")
    (git_repo / ".specguard").mkdir()
    try:
        (git_repo / ".specguard" / "approved.tmp").symlink_to(precious)
    except OSError:  # Windows without the symlink privilege
        pytest.skip("this OS account may not create symlinks")
    init_committed_spec(git_repo)
    assert run_cli(git_repo, "approve", "--yes")[0] == 0
    assert precious.read_text(encoding="utf-8") == "precious\n"


def test_a_corrupt_state_record_is_a_clean_cli_error(git_repo: Path, user_state_dir: Path) -> None:
    """An unusable record exits 2 with one line naming the file, for reads and for writes."""
    init_committed_spec(git_repo)
    record = user_state_dir / "projects" / f"{project_key(git_repo.resolve())}.json"
    record.write_text("<<<<<<< not a record\n", encoding="utf-8")
    for command in (("show",), ("check",), ("use", "specs/calc.spec.yaml")):
        code, out = run_cli(git_repo, *command)
        message = " ".join(out.split())  # a long temp path makes the terminal wrap the line
        assert (code, "Delete it" in message, "Traceback" in message) == (2, True, False)
    assert record.read_text(encoding="utf-8") == "<<<<<<< not a record\n"
