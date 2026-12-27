"""Approval and the active pointer belong to a user and a checkout, never to the repository."""

import hashlib
from pathlib import Path

import pytest

from specguard.adapters.wiring import build_services
from specguard.infrastructure.state_location import project_key
from tests.cli_helpers import INTENT, init_committed_spec, run_as_person, run_cli
from tests.conftest import git

PLANTED = "specs/planted.spec.yaml"
INIT_TWO = ("init", "two", "-t", "a.py", *INTENT)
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
    text = f"{PLANTED_TEXT}base_ref: {git(git_repo, 'rev-parse', 'HEAD').strip()}\n"
    fingerprint = hashlib.sha256(text.encode("utf-8")).hexdigest()
    _plant(git_repo, PLANTED, text)
    _plant(git_repo, ".specguard/active", f"{PLANTED}\n")
    _plant(git_repo, ".specguard/approved", f"{fingerprint}\n")
    code, out = run_cli(git_repo, "check")
    assert (code, "No active spec" in out) == (2, True)
    build_services(git_repo).spec.activate(PLANTED, keep_approval=True)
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
    assert "Approval: NOT APPROVED" in run_as_person(clone, "use", "specs/calc.spec.yaml")[1]
    assert run_as_person(clone, "approve", "--yes")[0] == 0
    assert "Approval: approved" in run_cli(clone, "show")[1]
    assert "Approval: approved" in run_cli(git_repo, "show")[1]


def test_the_project_receives_only_the_assumption_log(git_repo: Path, user_state_dir: Path) -> None:
    """init, use and approve write one record in the user's state directory, not the project."""
    init_committed_spec(git_repo)
    assert run_as_person(git_repo, "use", "specs/calc.spec.yaml")[0] == 0
    assert run_as_person(git_repo, "approve", "--yes")[0] == 0
    assert not (git_repo / ".specguard").exists()
    assert run_cli(git_repo, "assumptions", "--add", "a guess")[0] == 0
    assert [path.name for path in (git_repo / ".specguard").iterdir()] == ["assumptions.jsonl"]
    records = [path.name for path in (user_state_dir / "projects").iterdir()]
    assert records == [f"{project_key(git_repo.resolve())}.json"]


def test_approval_never_writes_through_a_link_planted_in_the_project(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Approval writes nothing under .specguard, so a link planted there is never followed."""
    precious = tmp_path_factory.mktemp("outside") / "precious.txt"
    precious.write_text("precious\n", encoding="utf-8")
    (git_repo / ".specguard").mkdir()
    try:
        (git_repo / ".specguard" / "approved.tmp").symlink_to(precious)
    except OSError:  # Windows without the symlink privilege
        pytest.skip("this OS account may not create symlinks")
    init_committed_spec(git_repo, "--allow-dirty")
    assert precious.read_text(encoding="utf-8") == "precious\n"


def test_a_corrupt_state_record_is_a_clean_cli_error(git_repo: Path, user_state_dir: Path) -> None:
    """An unusable record exits 2 in one line naming the file; the advice it gives then works."""
    init_committed_spec(git_repo)
    record = user_state_dir / "projects" / f"{project_key(git_repo.resolve())}.json"
    record.write_text("<<<<<<< not a record\n", encoding="utf-8")
    spec = "specs/calc.spec.yaml"
    for command in (("show",), ("check",), ("use", spec), ("approve",), ("done",), INIT_TWO):
        code, out = run_as_person(git_repo, *command)
        message = " ".join(out.split())  # a long temp path makes the terminal wrap the line
        assert (code, "Delete it" in message, "Traceback" in message) == (2, True, False)
    assert record.read_text(encoding="utf-8") == "<<<<<<< not a record\n"
    assert [path.name for path in (git_repo / "specs").iterdir()] == ["calc.spec.yaml"]
    record.unlink()
    for command in (("use", spec), ("approve", "--yes")):
        assert run_as_person(git_repo, *command)[0] == 0
    assert "Approval: approved" in run_cli(git_repo, "show")[1]


def test_a_failed_init_leaves_no_spec_and_can_be_repeated(
    git_repo: Path, user_state_dir: Path
) -> None:
    """When state cannot be written, init removes its spec file instead of stranding it."""
    user_state_dir.rmdir()
    user_state_dir.write_text("a file where the directory should be", encoding="utf-8")
    code, out = run_cli(git_repo, *INIT_TWO)
    assert (code, "Cannot write specguard state" in " ".join(out.split())) == (2, True)
    assert not (git_repo / "specs" / "two.spec.yaml").exists()
    user_state_dir.unlink()
    assert run_cli(git_repo, *INIT_TWO)[0] == 0
    assert "Approval: NOT APPROVED" in run_cli(git_repo, "show")[1]
