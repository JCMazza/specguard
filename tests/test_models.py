"""Domain model invariants and edge cases."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from specguard.domain.logged_text import MAX_ASSUMPTION_CHARS
from specguard.domain.models import Assumption, AtomicSpec, Invariant
from specguard.domain.policy import Policy
from specguard.domain.results import CommandResult
from tests.builders import make_spec

LOGGED_AT = datetime(2026, 1, 1, tzinfo=UTC)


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
    assert spec.policy.strict_scope is False
    assert spec.policy.locked_patterns == ("*.locked.test.*",)


@pytest.mark.parametrize(
    "raw",
    [
        {"max_changed_files": 0},
        {"max_diff_lines": -5},
        {"locked_patterns": [""]},
        {"require_tests": "maybe"},
        {"strict_scope": "maybe"},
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


@pytest.mark.parametrize(
    "change",
    [
        {"text": ""},
        {"text": " \n\t"},
        {"text": "x" * (MAX_ASSUMPTION_CHARS + 1)},
        {"spec_id": ""},
        {"spec_id": "Not A Slug"},
        {"logged_at": datetime(2026, 1, 1)},
        {"logged_at": "2026-01-01T00:00:00"},
    ],
)
def test_assumption_holds_what_its_docstring_promises(change: dict[str, object]) -> None:
    """A blank or oversized text, an id no spec can have and a naive timestamp are rejected."""
    record = {"spec_id": "demo", "text": "a guess", "logged_at": LOGGED_AT, **change}
    with pytest.raises(ValidationError):
        Assumption.model_validate(record)


def test_assumption_accepts_a_text_of_exactly_the_limit() -> None:
    """The limit counts characters and is inclusive."""
    longest = Assumption(spec_id="demo", text="\u00e9" * MAX_ASSUMPTION_CHARS, logged_at=LOGGED_AT)
    assert len(longest.text) == MAX_ASSUMPTION_CHARS
