"""Human approval: agents propose contracts, only humans ratify them."""

from pathlib import Path
from typing import cast

import pytest

from specguard.adapters.cli_support import EXIT_DECLINED, EXIT_ERROR
from specguard.adapters.wiring import ROOT_ENV
from specguard.domain.models import Mode
from specguard.domain.results import RuleStatus
from specguard.rules.spec_integrity_rule import SpecIntegrityRule
from tests.builders import make_ctx, make_draft
from tests.cli_helpers import INTENT, run_as_person, run_cli
from tests.conftest import disk_approvals, disk_spec_service, git
from tests.mcp_helpers import call

PROPOSAL: dict[str, object] = {
    "spec_id": "race-cart-update",
    "touches": ["cart.py"],
    "intent": "The last write wins.",
    "check_cmd": "git --version",
}


@pytest.mark.parametrize(
    ("approved", "mode", "status"),
    [
        (True, Mode.IMPLEMENTATION, RuleStatus.PASS),
        (False, Mode.IMPLEMENTATION, RuleStatus.FAIL),
        (False, Mode.AUTHORING, RuleStatus.WARN),
    ],
)
def test_spec_integrity_gate(approved: bool, mode: Mode, status: RuleStatus) -> None:
    """Unapproved specs fail while implementing and only warn while humans author them."""
    result = SpecIntegrityRule().evaluate(make_ctx(mode=mode, approved=approved))
    assert (result.status, result.rule_id) == (status, "spec-integrity")


def test_approval_pins_exact_text_and_survives_restarts(tmp_path: Path) -> None:
    """Approval is persisted, and any later edit to the spec invalidates it."""
    approvals = disk_approvals(tmp_path)
    proposed = disk_spec_service(tmp_path)[0].init_spec(make_draft())
    assert not approvals.review(proposed).approved
    approvals.approve(approvals.review(proposed))
    fresh, restarted = disk_spec_service(tmp_path)[0], disk_approvals(tmp_path)
    assert restarted.review(fresh.active_spec()).approved
    spec_file = tmp_path / "specs/x.spec.yaml"
    spec_file.write_text(spec_file.read_text("utf-8") + "# edited\n", encoding="utf-8")
    assert not restarted.review(fresh.active_spec()).approved


def test_approving_one_spec_keeps_the_others_approved(tmp_path: Path) -> None:
    """Each spec has its own approval, so switching back needs no second review."""
    service, approvals = disk_spec_service(tmp_path)[0], disk_approvals(tmp_path)
    first = service.init_spec(make_draft("first"))
    second = service.init_spec(make_draft("second", ("b.py",)))
    for proposed in (first, second):
        approvals.approve(approvals.review(proposed))
    assert approvals.review(service.activate(first.path, keep_approval=True)).approved
    third = service.init_spec(make_draft("third", ("c.py",)))
    standing = [approvals.review(spec).approved for spec in (first, second, third)]
    assert standing == [True, True, False]


def test_cli_approve_shows_the_spec_and_asks(git_repo: Path) -> None:
    """`approve` prints the whole contract before it asks, declines on 'n' and approves on 'y'."""
    run_cli(git_repo, "init", "x", "-t", "a.py", *INTENT)
    assert run_as_person(git_repo, "approve", "--yes")[0] == 0
    spec_file = git_repo / "specs/x.spec.yaml"
    weakened = spec_file.read_text("utf-8").replace('["*.locked.test.*", "*_locked_test.go"]', "[]")
    spec_file.write_text(weakened, encoding="utf-8")
    assert "NOT APPROVED" in run_cli(git_repo, "show")[1]
    code, declined = run_as_person(git_repo, "approve", answer="n\n")
    shown, asked, _ = declined.partition("Approve this contract")
    contract = ("spec: x", "  - a.py", "runs: pytest -q", "locked_patterns: []  (locks no file)")
    assert (asked, [part for part in contract if part not in shown]) == (
        "Approve this contract",
        [],
    )
    assert (code, "NOT APPROVED" in run_cli(git_repo, "show")[1]) == (EXIT_DECLINED, True)
    assert run_as_person(git_repo, "approve", answer="y\n")[0] == 0
    assert "Approval: approved" in run_cli(git_repo, "show")[1]


def _statuses(report: dict[str, object]) -> dict[str, object]:
    """Map rule id to status in a JSON verification report."""
    results = cast("list[dict[str, object]]", report["results"])
    return {str(result["rule_id"]): result["status"] for result in results}


def test_agent_proposal_needs_human_approval_end_to_end(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """frame_task -> init_spec proposes; only approval and then real work make it pass."""
    cart = git_repo / "cart.py"
    cart.write_text("def update_cart(): return 1\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "the code the task starts from")
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    instruction = str(
        call("frame_task", {"rough_idea": "race in cart update"})["agent_instruction"]
    )
    assert instruction.endswith("run `specguard approve` before you implement.")
    assert call("init_spec", PROPOSAL)["approved"] is False
    unapproved = _statuses(call("verify_implementation"))
    assert (unapproved["spec-integrity"], unapproved["invariants"]) == ("fail", "fail")
    assert run_cli(git_repo, "approve", "--yes")[0] == EXIT_ERROR
    assert call("verify_implementation")["passed"] is False
    assert run_as_person(git_repo, "approve", "--yes")[0] == 0
    untouched = call("verify_implementation")
    assert (untouched["passed"], _statuses(untouched)["touched-files"]) == (False, "fail")
    cart.write_text("def update_cart(): return 2\n", encoding="utf-8")
    assert call("verify_implementation")["passed"] is True
