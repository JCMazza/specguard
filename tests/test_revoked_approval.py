"""A revoked approval keeps what its user last saw, so revoking cannot hide a tampered lock."""

import json
from pathlib import Path
from typing import cast

import pytest

from specguard.adapters import mcp_server
from specguard.adapters.wiring import ROOT_ENV
from specguard.rules.locked_test_rule import UNAPPROVED_DIFFERS
from specguard.rules.spec_integrity_rule import REVOKED, REVOKED_AND_EDITED
from tests.cli_helpers import INTENT, run_as_person, run_cli
from tests.conftest import git

SPEC = "specs/calc.spec.yaml"
LOCKED = "tests/calc.locked.test.py"
INIT = ("init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", "git --version")
CHANGED = ("Changed since your last approval:", f"- modified: {LOCKED}")
Gate = tuple[object, object, object]


def _gates(root: Path) -> dict[str, Gate]:
    """Run `check --json` and return each gate's status, message and findings."""
    report = json.loads(run_cli(root, "check", "--json")[1])
    results = cast("list[dict[str, object]]", report["results"])
    return {str(r["rule_id"]): (r["status"], r["message"], r["findings"]) for r in results}


def _approved_then_weakened(root: Path) -> None:
    """Approve a spec with one locked test, then weaken that test as an agent would."""
    assert run_cli(root, *INIT)[0] == 0
    (root / "tests").mkdir()
    (root / LOCKED).write_text("assert add(1, 2) == 3\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "locked test")
    assert run_as_person(root, "approve", "--yes")[0] == 0
    (root / LOCKED).write_text("assert True\n", encoding="utf-8")


def _assert_tamper_is_shown(root: Path, integrity: str) -> None:
    """Check that the gate names the weakened test and the approval panel shows it.

    Args:
        root: The project.
        integrity: The message spec-integrity must give for the spec itself.
    """
    gates = _gates(root)
    assert gates["locked-tests"] == ("fail", UNAPPROVED_DIFFERS, [f"modified: {LOCKED}"])
    assert gates["spec-integrity"] == ("fail", integrity, [SPEC])
    code, panel = run_as_person(root, "approve", "--yes")
    assert (code, [line in panel for line in CHANGED]) == (0, [True, True])
    assert _gates(root)["locked-tests"][:2] == (
        "pass",
        "1 locked file(s) match the approved snapshot.",
    )


def test_use_without_a_person_does_not_erase_what_was_locked(git_repo: Path) -> None:
    """Approve, weaken the locked test, `use` headless: check names it and approve shows it."""
    _approved_then_weakened(git_repo)
    code, out = run_cli(git_repo, "use", SPEC)
    assert (code, "Approval: NOT APPROVED" in out) == (0, True)
    assert "Approval: NOT APPROVED" in run_as_person(git_repo, "use", SPEC)[1]
    _assert_tamper_is_shown(git_repo, REVOKED)


def test_proposing_the_spec_again_does_not_erase_what_was_locked(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An agent that deletes the spec and proposes it again over MCP hides nothing either."""
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    _approved_then_weakened(git_repo)
    (git_repo / SPEC).unlink()
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "weaken the test, drop the spec")
    mcp_server.init_spec(
        spec_id="calc", touches=["calc.py"], intent=INTENT[1], check_cmd="git --version"
    )
    # The new proposal starts from another commit, so its text is not the approved one.
    _assert_tamper_is_shown(git_repo, REVOKED_AND_EDITED)
