"""SpecDraft: the request that `init` and the MCP `init_spec` tool turn into a contract."""

from dataclasses import MISSING, fields

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.services.spec_draft import SpecDraft
from tests.builders import make_draft


def test_draft_defaults_title_to_id_and_trims_the_intent() -> None:
    """Without a title the id is used; the intent is kept as given, minus its outer blanks."""
    spec = make_draft("cart-race", ("cart.py",), intent="  Last write wins.\n").to_spec()
    assert (spec.title, spec.intent, spec.invariants[0].command) == (
        "cart-race",
        "Last write wins.",
        "pytest -q",
    )


@pytest.mark.parametrize("blank", ["", "   ", "\n\t"])
def test_a_draft_without_an_intent_is_rejected(blank: str) -> None:
    """No placeholder stands in for a missing intent: a blank one is a validation error."""
    with pytest.raises(SpecValidationError, match="Invalid spec 'x': intent"):
        make_draft(intent=blank).to_spec()


def test_drafts_take_keyword_arguments_only() -> None:
    """No field is positional, and only the optional ones have defaults."""
    required = [field.name for field in fields(SpecDraft) if field.default is MISSING]
    assert all(field.kw_only for field in fields(SpecDraft))
    assert required == ["spec_id", "touches", "intent"]
