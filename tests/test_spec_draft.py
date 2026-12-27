"""SpecDraft: the request that `init` and the MCP `init_spec` tool turn into a contract."""

from dataclasses import MISSING, fields

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.services.spec_draft import SpecDraft
from tests.builders import make_draft
from tests.fake_runners import HEAD_SHA


def test_draft_defaults_title_to_id_and_trims_the_intent() -> None:
    """Without a title the id is used; the intent loses its outer blanks; the base is kept."""
    spec = make_draft("cart-race", ("cart.py",), intent="  Last write wins.\n").to_spec(HEAD_SHA)
    assert (spec.title, spec.intent, spec.invariants[0].command, spec.base_ref) == (
        "cart-race",
        "Last write wins.",
        "pytest -q",
        HEAD_SHA,
    )


@pytest.mark.parametrize("command", ["pytest -q", 'uv run pytest -k "a b"'])
def test_the_starter_invariant_is_described_by_what_it_proves(command: str) -> None:
    """The description names the command and the outcome that counts as passing."""
    check = make_draft(check_cmd=command).to_spec(HEAD_SHA).invariants[0]
    assert (check.id, check.description, check.command) == (
        "checks-pass",
        f"`{command}` exits 0",
        command,
    )


@pytest.mark.parametrize("blank", ["", "   ", "\n\t"])
def test_a_draft_without_an_intent_is_rejected(blank: str) -> None:
    """No placeholder stands in for a missing intent: a blank one is a validation error."""
    with pytest.raises(SpecValidationError, match="Invalid spec 'x': intent"):
        make_draft(intent=blank).to_spec(HEAD_SHA)


def test_a_draft_cannot_be_given_a_base_that_moves() -> None:
    """The draft's base is resolved before it becomes a spec; an unresolved ref is refused."""
    with pytest.raises(SpecValidationError, match="Invalid spec 'x': base_ref: base_ref must be"):
        make_draft().to_spec("HEAD")


def test_drafts_take_keyword_arguments_only() -> None:
    """No field is positional, and only the optional ones have defaults."""
    required = [field.name for field in fields(SpecDraft) if field.default is MISSING]
    assert all(field.kw_only for field in fields(SpecDraft))
    assert required == ["spec_id", "touches", "intent", "check_cmd"]
