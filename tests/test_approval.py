"""Human approval: agents propose contracts, only humans ratify them."""

from pathlib import Path
from typing import cast

import pytest

from specguard.adapters.cli import app
from specguard.adapters.wiring import ROOT_ENV
from specguard.domain.models import Mode
from specguard.domain.results import RuleStatus
from specguard.rules.spec_integrity_rule import SpecIntegrityRule
from tests.builders import make_ctx, make_draft
from tests.cli_helpers import INTENT, RUNNER, WIDE, run_cli
from tests.conftest import disk_spec_service
from tests.test_mcp_server import _call  # pyright: ignore[reportPrivateUsage]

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
    service, _ = disk_spec_service(tmp_path)
    proposed = service.init_spec(make_draft(), approve=False)
    assert not service.is_approved(proposed)
    service.approve(proposed)
    fresh, _ = disk_spec_service(tmp_path)
    assert fresh.is_approved(fresh.active_spec())
    spec_file = tmp_path / "specs/x.spec.yaml"
    spec_file.write_text(spec_file.read_text("utf-8") + "# edited\n", encoding="utf-8")
    assert not fresh.is_approved(fresh.active_spec())


def test_approving_one_spec_keeps_the_others_approved(tmp_path: Path) -> None:
    """Each spec has its own approval, so switching back needs no second review."""
    service, _ = disk_spec_service(tmp_path)
    first = service.init_spec(make_draft("first"), approve=True)
    service.init_spec(make_draft("second", ("b.py",)), approve=True)
    assert service.is_approved(service.activate(first.path, approve=False))
    proposed = service.init_spec(make_draft("third", ("c.py",)), approve=False)
    assert (service.is_approved(proposed), service.is_approved(first)) == (False, True)


def test_cli_approve_shows_the_spec_and_asks(git_repo: Path) -> None:
    """`approve` prints the whole contract before it asks, declines on 'n' and approves on 'y'."""
    run_cli(git_repo, "init", "x", "-t", "a.py", *INTENT)
    spec_file = git_repo / "specs/x.spec.yaml"
    weakened = spec_file.read_text("utf-8").replace('["*.locked.test.*"]', "[]")
    spec_file.write_text(weakened, encoding="utf-8")
    assert "NOT APPROVED" in run_cli(git_repo, "show")[1]
    args = ["-C", str(git_repo), "approve"]
    declined = RUNNER.invoke(app, args, input="n\n", env=WIDE)
    shown, asked, _ = declined.output.partition("Approve this contract")
    contract = ("spec: x", "  - a.py", "runs: pytest -q", "locked_patterns: []  (locked-test gate")
    assert (asked, [part for part in contract if part not in shown]) == (
        "Approve this contract",
        [],
    )
    assert (declined.exit_code, "Not approved." in declined.output) == (1, True)
    assert RUNNER.invoke(app, args, input="y\n", env=WIDE).exit_code == 0
    assert "Approval: approved" in run_cli(git_repo, "show")[1]


def _statuses(report: dict[str, object]) -> dict[str, object]:
    """Map rule id to status in a JSON verification report."""
    results = cast("list[dict[str, object]]", report["results"])
    return {str(result["rule_id"]): result["status"] for result in results}


def test_agent_proposal_needs_human_approval_end_to_end(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """frame_task -> init_spec proposes; its commands don't run until `specguard approve`."""
    (git_repo / "cart.py").write_text("def update_cart(): return 1\n", encoding="utf-8")
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    instruction = str(
        _call("frame_task", {"rough_idea": "race in cart update"})["agent_instruction"]
    )
    assert instruction.endswith("run `specguard approve` before you implement.")
    assert _call("init_spec", PROPOSAL)["title"] == "race-cart-update"
    report = _call("verify_implementation")
    statuses = _statuses(report)
    assert (report["passed"], statuses["spec-integrity"], statuses["invariants"]) == (
        False,
        "fail",
        "fail",
    )
    assert run_cli(git_repo, "approve", "--yes")[0] == 0
    assert _call("verify_implementation")["passed"] is True
