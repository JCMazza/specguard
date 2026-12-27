"""Approving again: a person is told what changed in the locked files since they last approved."""

import json
from pathlib import Path
from typing import cast

from specguard.domain.locked_changes import ChangeKind, LockedChange
from specguard.domain.models import ApprovalRecord, LockedFile
from specguard.rules.locked_test_rule import UNAPPROVED_DIFFERS
from specguard.services.approval_service import ApprovalService
from tests.builders import FINGERPRINT, make_loaded
from tests.cli_helpers import INTENT, run_as_person, run_cli
from tests.fake_runners import FakeChangeSet
from tests.fake_state import FakeApprovalStore
from tests.fakes import FakeLockedFiles, FakeRepository

LOCKED = "tests/calc.locked.test.py"
INIT = ("init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", "git --version")
HEADING = "Changed since your last approval:"
MODIFIED = f"  - modified: {LOCKED}"


def _changes_since(fingerprint: str | None) -> tuple[LockedChange, ...]:
    """Review a spec whose locked file was edited after an approval of the given text, if any."""
    store, loaded = FakeApprovalStore(), make_loaded()
    if fingerprint is not None:
        pinned = (LockedFile(path=LOCKED, sha256="approved"),)
        store.approve(loaded.path, ApprovalRecord(fingerprint=fingerprint, locked=pinned))
    now, repo = FakeLockedFiles((LockedFile(path=LOCKED, sha256="edited"),)), FakeRepository()
    service = ApprovalService(repo, store, FakeChangeSet(), now, log=repo)
    return service.review(loaded).locked_changes


def test_a_review_compares_the_locked_files_with_the_last_approval_of_any_text() -> None:
    """The record counts whether or not it still approves: its files are the last ones seen."""
    edited = (LockedChange(path=LOCKED, kind=ChangeKind.MODIFIED),)
    assert _changes_since(FINGERPRINT) == edited
    assert _changes_since("the-text-before-an-edit") == edited


def test_a_first_review_has_nothing_to_compare_with() -> None:
    """Without an earlier approval every locked file is simply what will be pinned."""
    assert _changes_since(None) == ()


def _approve(root: Path) -> str:
    """Approve as a person and return the printed panel."""
    code, output = run_as_person(root, "approve", "--yes")
    assert code == 0
    return output


def _locked_gate(root: Path) -> tuple[object, object, object]:
    """Run `check --json` and return the locked-tests status, message and findings."""
    report = json.loads(run_cli(root, "check", "--json")[1])
    results = cast("list[dict[str, object]]", report["results"])
    gate = next(result for result in results if result["rule_id"] == "locked-tests")
    return gate["status"], gate["message"], gate["findings"]


def _approved_then_weakened(root: Path) -> str:
    """Approve a spec with one locked test, then weaken the test; return the first panel."""
    assert run_cli(root, *INIT)[0] == 0
    (root / "tests").mkdir()
    (root / LOCKED).write_text("assert add(1, 2) == 3\n", encoding="utf-8")
    first = _approve(root)
    (root / LOCKED).write_text("assert True\n", encoding="utf-8")
    return first


def test_approving_again_names_the_locked_file_that_changed(git_repo: Path) -> None:
    """The first panel has no such section; the second names the edit; then it is pinned."""
    first = _approved_then_weakened(git_repo)
    assert HEADING not in first
    assert MODIFIED in run_cli(git_repo, "show")[1]
    again = _approve(git_repo)
    assert f"Locked files (1): {LOCKED}" in again
    assert again.index(HEADING) < again.index(MODIFIED)
    assert HEADING not in run_cli(git_repo, "show")[1]


def test_editing_the_spec_as_well_hides_the_change_from_nobody(git_repo: Path) -> None:
    """With the approval void, `check` and the next approval still name the locked file."""
    _approved_then_weakened(git_repo)
    with (git_repo / "specs" / "calc.spec.yaml").open("a", encoding="utf-8") as spec:
        spec.write("# scope note\n")
    assert _locked_gate(git_repo) == ("fail", UNAPPROVED_DIFFERS, [f"modified: {LOCKED}"])
    assert MODIFIED in _approve(git_repo)
    assert _locked_gate(git_repo)[0] == "pass"
