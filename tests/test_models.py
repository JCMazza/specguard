"""Domain model invariants and edge cases."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from specguard.domain.models import (
    Assumption,
    AtomicSpec,
    CommandResult,
    Invariant,
    Mode,
    RuleResult,
    RuleStatus,
    VerificationReport,
)
from tests.fakes import make_spec


def test_invariant_argv_respects_quotes() -> None:
    inv = Invariant(id="i", description="d", command='pytest -k "a and b"')
    assert inv.argv == ("pytest", "-k", "a and b")


@pytest.mark.parametrize("command", ["   ", 'echo "unbalanced'])
def test_invariant_rejects_unparsable_commands(command: str) -> None:
    with pytest.raises(ValidationError):
        Invariant(id="i", description="d", command=command)


@pytest.mark.parametrize("spec_id", ["Upper", "-leading", "has space", ""])
def test_spec_id_must_be_slug(spec_id: str) -> None:
    with pytest.raises(ValidationError):
        make_spec(spec_id=spec_id)


def test_spec_requires_at_least_one_touch() -> None:
    with pytest.raises(ValidationError):
        make_spec(touches=())


def test_spec_forbids_unknown_fields() -> None:
    raw = {"id": "x", "title": "t", "intent": "i", "touches": ["a"], "surprise": 1}
    with pytest.raises(ValidationError):
        AtomicSpec.model_validate(raw)


def test_models_are_frozen() -> None:
    spec = make_spec()
    with pytest.raises(ValidationError):
        spec.title = "changed"


def test_spec_defaults() -> None:
    spec = make_spec()
    assert spec.base_ref == "HEAD"
    assert spec.invariants == ()


@pytest.mark.parametrize(
    ("result", "ok"),
    [
        (CommandResult(exit_code=0), True),
        (CommandResult(exit_code=1), False),
        (CommandResult(exit_code=0, timed_out=True), False),
    ],
)
def test_command_result_ok(result: CommandResult, ok: bool) -> None:
    assert result.ok is ok


def _report(*statuses: RuleStatus) -> VerificationReport:
    results = tuple(
        RuleResult(rule_id=f"r{i}", status=s, message="m") for i, s in enumerate(statuses)
    )
    return VerificationReport(spec_id="demo", mode=Mode.IMPLEMENTATION, results=results)


def test_report_passes_with_warnings_only() -> None:
    assert _report(RuleStatus.PASS, RuleStatus.WARN).passed is True


def test_report_fails_on_any_failure() -> None:
    report = _report(RuleStatus.PASS, RuleStatus.FAIL)
    assert report.passed is False
    assert report.model_dump()["passed"] is False


def test_empty_report_passes_vacuously() -> None:
    assert _report().passed is True


def test_assumption_requires_text() -> None:
    with pytest.raises(ValidationError):
        Assumption(spec_id="demo", text="", logged_at=datetime.now(UTC))
