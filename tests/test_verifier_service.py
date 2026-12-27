"""VerifierService aggregation with fake rules, repository and change set."""

import pytest

from specguard.domain.exceptions import NoActiveSpecError
from specguard.domain.models import ApprovalRecord, Mode
from specguard.domain.ports import VerificationRulePort
from specguard.domain.results import RuleStatus
from specguard.services.verifier_service import VerifierService
from tests.builders import FINGERPRINT, SPEC_PATH, edits, make_loaded, make_spec
from tests.fake_rules import ExplodingRule, StaticRule, gate_set
from tests.fake_runners import FakeChangeSet
from tests.fake_state import FakeApprovalStore, active_fakes
from tests.fakes import FakeRepository


def _verifier(*rules: VerificationRulePort, changed: tuple[str, ...] = ()) -> VerifierService:
    """Build a verifier over an active demo spec and a fixed change set."""
    repo, store = active_fakes(make_loaded())
    return VerifierService(repo, store, FakeChangeSet(edits(*changed)), gate_set(*rules))


def test_rules_run_in_order_with_shared_context() -> None:
    """Rules run in injection order and all receive the same context."""
    first, second = StaticRule("one"), StaticRule("two", RuleStatus.WARN)
    report = _verifier(first, second, changed=("src/app.py",)).verify(Mode.AUTHORING)
    assert [r.rule_id for r in report.results] == ["one", "two", "commands"]
    assert report.passed is True
    assert report.mode is Mode.AUTHORING
    assert first.seen == second.seen
    assert first.seen[0].changed_files == ("src/app.py",)


def test_any_failure_fails_report() -> None:
    """One failing rule fails the whole report."""
    verifier = _verifier(StaticRule("ok"), StaticRule("bad", RuleStatus.FAIL))
    report = verifier.verify(Mode.IMPLEMENTATION)
    assert report.passed is False
    assert report.spec_id == "demo"


def test_change_set_queried_with_spec_base_ref() -> None:
    """The change set is computed against the spec's own base_ref."""
    changes, base = FakeChangeSet(), "b" * 40
    repo, store = active_fakes(make_loaded(make_spec(base_ref=base)))
    VerifierService(repo, store, changes, gate_set(StaticRule("r"))).verify(Mode.IMPLEMENTATION)
    assert set(changes.refs) == {base}


def test_approval_must_match_this_spec_path_and_this_text() -> None:
    """Rules see an approval only when the store pins the active path at its current text."""
    rule = StaticRule("r")
    repo, store = active_fakes(make_loaded())
    verifier = VerifierService(repo, store, FakeChangeSet(), gate_set(rule))
    approvals = (
        ("specs/other.spec.yaml", FINGERPRINT),
        (SPEC_PATH, "text-approved-before-an-edit"),
        (SPEC_PATH, FINGERPRINT),
    )
    verifier.verify(Mode.IMPLEMENTATION)
    for path, fingerprint in approvals:
        store.approve(path, ApprovalRecord(fingerprint=fingerprint))
        verifier.verify(Mode.IMPLEMENTATION)
    assert [ctx.approved for ctx in rule.seen] == [False, False, False, True]
    assert [ctx.approval for ctx in rule.seen[2:]] == [None, store.approvals[SPEC_PATH]]


def test_an_approval_of_an_earlier_text_is_passed_on_as_such() -> None:
    """Rules get the record that no longer approves, so they can say what changed since it."""
    rule = StaticRule("r")
    repo, store = active_fakes(make_loaded())
    verifier = VerifierService(repo, store, FakeChangeSet(), gate_set(rule))
    earlier = ApprovalRecord(fingerprint="text-approved-before-an-edit")
    current = ApprovalRecord(fingerprint=FINGERPRINT)
    verifier.verify(Mode.IMPLEMENTATION)
    for record in (earlier, current):
        store.approve(SPEC_PATH, record)
        verifier.verify(Mode.IMPLEMENTATION)
    seen = [(ctx.approval, ctx.earlier_approval) for ctx in rule.seen]
    assert seen == [(None, None), (None, earlier), (current, None)]


def test_crashing_rule_fails_closed_and_others_still_run(caplog: pytest.LogCaptureFixture) -> None:
    """A crashing rule yields FAIL with the error, is logged, and later rules still run."""
    after = StaticRule("after")
    report = _verifier(ExplodingRule("explodes"), after).verify(Mode.IMPLEMENTATION)
    crashed = report.results[0]
    assert crashed.status is RuleStatus.FAIL
    assert crashed.message == "Rule crashed: RuntimeError: boom"
    assert len(after.seen) == 1
    assert "explodes crashed" in caplog.text


def test_requires_at_least_one_rule() -> None:
    """A verifier with no rules would pass everything, so construction refuses it."""
    with pytest.raises(ValueError, match="at least one"):
        VerifierService(FakeRepository(), FakeApprovalStore(), FakeChangeSet(), gate_set())


def test_missing_active_spec_propagates() -> None:
    """Without an active spec, the error names the root searched and both ways forward."""
    verifier = VerifierService(
        FakeRepository(), FakeApprovalStore(), FakeChangeSet(), gate_set(StaticRule("r"))
    )
    with pytest.raises(NoActiveSpecError) as caught:
        verifier.verify(Mode.IMPLEMENTATION)
    assert str(caught.value) == (
        "No active spec in project root '/project'. CLI: `specguard init <id> --touch <file> "
        '--intent "<behaviour>"` or `specguard use <spec file>`. '
        "MCP: call frame_task, then init_spec."
    )
