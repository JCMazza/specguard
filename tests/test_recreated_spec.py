"""A spec file that init creates is new: an approval left at its path does not carry over."""

from pathlib import Path

import pytest

from specguard.adapters import mcp_server
from specguard.adapters.wiring import ROOT_ENV
from specguard.domain.results import RuleStatus
from tests.builders import make_draft
from tests.cli_helpers import INTENT, run_cli
from tests.conftest import disk_spec_service

LENIENT = "specs/lenient.spec.yaml"
INIT_LENIENT = ("init", "lenient", "-t", "a.py", *INTENT, "--check-cmd", "git --version")
INIT_STRICT = ("init", "strict", "-t", "a.py", *INTENT, "--check-cmd", "git no-such-subcommand")


def test_an_agent_cannot_revive_an_approval_by_recreating_the_spec(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Deleting an approved spec and proposing it again, byte for byte, leaves it unapproved."""
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    assert (run_cli(git_repo, *INIT_LENIENT)[0], run_cli(git_repo, *INIT_STRICT)[0]) == (0, 0)
    approved_text = (git_repo / LENIENT).read_bytes()
    (git_repo / "a.py").write_text("x = 2\n", encoding="utf-8")
    assert run_cli(git_repo, "check")[0] == 1
    (git_repo / LENIENT).unlink()
    mcp_server.init_spec(
        spec_id="lenient", touches=["a.py"], intent=INTENT[1], check_cmd="git --version"
    )
    assert (git_repo / LENIENT).read_bytes() == approved_text
    report = mcp_server.verify_implementation()
    statuses = {result.rule_id: result.status for result in report.results}
    gates = (statuses["spec-integrity"], statuses["invariants"])
    assert (report.passed, *gates) == (False, RuleStatus.FAIL, RuleStatus.FAIL)
    assert "NOT APPROVED" in run_cli(git_repo, "show")[1]


def test_a_proposal_for_a_recreated_spec_leaves_other_approvals_alone(tmp_path: Path) -> None:
    """Only the recreated path loses its approval; switching back to another spec still works."""
    service, _ = disk_spec_service(tmp_path)
    first = service.init_spec(make_draft("first"), approve=True)
    second = service.init_spec(make_draft("second", ("b.py",)), approve=True)
    (tmp_path / first.path).unlink()
    again = service.init_spec(make_draft("first"), approve=False)
    assert (again.fingerprint, service.is_approved(again)) == (first.fingerprint, False)
    assert service.is_approved(service.activate(second.path, approve=False))


def test_a_person_recreating_a_spec_approves_only_the_new_text(tmp_path: Path) -> None:
    """A person's init approves the text it just wrote, not the text approved there before."""
    service, _ = disk_spec_service(tmp_path)
    old = service.init_spec(make_draft(), approve=True)
    (tmp_path / old.path).unlink()
    new = service.init_spec(make_draft(touches=("b.py",)), approve=True)
    assert (service.is_approved(new), service.is_approved(old)) == (True, False)
