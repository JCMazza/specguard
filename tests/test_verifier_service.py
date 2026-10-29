"""VerifierService aggregation with fake rules, repository and change set."""

import pytest

from specguard.domain.exceptions import NoActiveSpecError
from specguard.domain.models import Mode, RuleStatus
from specguard.domain.ports import VerificationRulePort
from specguard.services.verifier_service import VerifierService
from tests.fakes import (
    ExplodingRule,
    FakeChangeSet,
    FakeRepository,
    StaticRule,
    make_loaded,
    make_spec,
)


def _verifier(*rules: VerificationRulePort, changed: tuple[str, ...] = ()) -> VerifierService:
    spec = make_spec().model_copy(update={"base_ref": "main"})
    return VerifierService(FakeRepository(active=make_loaded(spec)), FakeChangeSet(changed), rules)


def test_rules_run_in_order_with_shared_context() -> None:
    first, second = StaticRule("one"), StaticRule("two", RuleStatus.WARN)
    report = _verifier(first, second, changed=("src/app.py",)).verify(Mode.AUTHORING)
    assert [r.rule_id for r in report.results] == ["one", "two"]
    assert report.passed is True
    assert report.mode is Mode.AUTHORING
    assert first.seen == second.seen
    assert first.seen[0].changed_files == ("src/app.py",)


def test_any_failure_fails_report() -> None:
    report = _verifier(StaticRule("ok"), StaticRule("bad", RuleStatus.FAIL)).verify(
        Mode.IMPLEMENTATION
    )
    assert report.passed is False
    assert report.spec_id == "demo"


def test_change_set_queried_with_spec_base_ref() -> None:
    changes = FakeChangeSet()
    repo = FakeRepository(active=make_loaded(make_spec().model_copy(update={"base_ref": "v1"})))
    VerifierService(repo, changes, [StaticRule("r")]).verify(Mode.IMPLEMENTATION)
    assert changes.refs == ["v1"]


def test_crashing_rule_fails_closed_and_others_still_run(caplog: pytest.LogCaptureFixture) -> None:
    after = StaticRule("after")
    report = _verifier(ExplodingRule("explodes"), after).verify(Mode.IMPLEMENTATION)
    crashed = report.results[0]
    assert crashed.status is RuleStatus.FAIL
    assert crashed.message == "Rule crashed: RuntimeError: boom"
    assert len(after.seen) == 1
    assert "explodes crashed" in caplog.text


def test_requires_at_least_one_rule() -> None:
    with pytest.raises(ValueError, match="at least one"):
        VerifierService(FakeRepository(), FakeChangeSet(), [])


def test_missing_active_spec_propagates() -> None:
    verifier = VerifierService(FakeRepository(), FakeChangeSet(), [StaticRule("r")])
    with pytest.raises(NoActiveSpecError):
        verifier.verify(Mode.IMPLEMENTATION)
