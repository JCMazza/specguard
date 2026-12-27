"""Domain model invariants and edge cases."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from specguard.domain.models import Assumption, AtomicSpec, Invariant, Mode
from specguard.domain.policy import Policy
from specguard.domain.results import CommandResult, RuleResult, RuleStatus, VerificationReport
from tests.builders import make_spec


def test_invariant_argv_respects_quotes() -> None:
    """Quoted arguments stay together when the command is split into argv."""
    inv = Invariant(id="i", description="d", command='pytest -k "a and b"')
    assert inv.argv == ("pytest", "-k", "a and b")


@pytest.mark.parametrize("command", ["   ", 'echo "unbalanced'])
def test_invariant_rejects_unparsable_commands(command: str) -> None:
    """Blank commands and unbalanced quotes are rejected at validation time."""
    with pytest.raises(ValidationError):
        Invariant(id="i", description="d", command=command)


@pytest.mark.parametrize("spec_id", ["Upper", "-leading", "has space", ""])
def test_spec_id_must_be_slug(spec_id: str) -> None:
    """Spec ids must be lowercase slugs so they are safe as file names."""
    with pytest.raises(ValidationError):
        make_spec(spec_id=spec_id)


def test_spec_requires_at_least_one_touch() -> None:
    """A spec that touches nothing cannot be verified, so it is invalid."""
    with pytest.raises(ValidationError):
        make_spec(touches=())


def test_spec_forbids_unknown_fields() -> None:
    """Typos in spec keys fail loudly instead of being silently ignored."""
    raw = {**make_spec().model_dump(), "surprise": 1}
    with pytest.raises(ValidationError, match="surprise"):
        AtomicSpec.model_validate(raw)


def test_models_are_frozen() -> None:
    """Models cannot be mutated after validation."""
    spec = make_spec()
    with pytest.raises(ValidationError):
        spec.title = "changed"


def test_spec_defaults() -> None:
    """Invariants default to none and the policy to lenient settings; base_ref has no default."""
    spec = make_spec()
    assert AtomicSpec.model_fields["base_ref"].is_required()
    assert spec.invariants == ()
    assert spec.policy == Policy(require_tests=False, max_changed_files=None, max_diff_lines=None)
    assert spec.policy.locked_patterns == ("*.locked.test.*",)


@pytest.mark.parametrize(
    "raw",
    [
        {"max_changed_files": 0},
        {"max_diff_lines": -5},
        {"locked_patterns": [""]},
        {"require_tests": "maybe"},
        {"unknown_knob": True},
    ],
)
def test_policy_rejects_invalid_settings(raw: dict[str, object]) -> None:
    """Limits must be positive, patterns non-empty, flags boolean, keys known."""
    with pytest.raises(ValidationError):
        Policy.model_validate(raw)


@pytest.mark.parametrize(
    ("result", "ok"),
    [
        (CommandResult(exit_code=0), True),
        (CommandResult(exit_code=1), False),
        (CommandResult(exit_code=0, timed_out=True), False),
    ],
)
def test_command_result_ok(result: CommandResult, ok: bool) -> None:
    """Only a zero exit that did not time out counts as success."""
    assert result.ok is ok


def _report(*statuses: RuleStatus) -> VerificationReport:
    """Build a report with one result per status."""
    results = tuple(
        RuleResult(rule_id=f"r{i}", status=s, message="m") for i, s in enumerate(statuses)
    )
    return VerificationReport(spec_id="demo", mode=Mode.IMPLEMENTATION, results=results)


def test_report_passes_with_warnings_only() -> None:
    """Warnings are advisory and never fail a report."""
    assert _report(RuleStatus.PASS, RuleStatus.WARN).passed is True


def test_report_fails_on_any_failure() -> None:
    """A single FAIL fails the report, and `passed` is serialised for JSON consumers."""
    report = _report(RuleStatus.PASS, RuleStatus.FAIL)
    assert report.passed is False
    assert report.model_dump()["passed"] is False


def test_empty_report_passes_vacuously() -> None:
    """A report with no results has nothing failing."""
    assert _report().passed is True


def test_assumption_requires_text() -> None:
    """Empty assumptions are rejected by the model itself."""
    with pytest.raises(ValidationError):
        Assumption(spec_id="demo", text="", logged_at=datetime.now(UTC))
