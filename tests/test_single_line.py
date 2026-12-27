"""Invariant ids and commands are one line, whichever way they reach a spec."""

import pytest
from pydantic import ValidationError

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.invariant import Invariant
from specguard.infrastructure.spec_parser import parse_spec
from tests.builders import YAML_BASE

WAY_OUT = (
    "must be a single line with no trailing line break"
    " (in YAML use a plain or quoted value, or a block scalar with |- or >-)"
)
SPEC = (
    f"id: x\ntitle: t\nintent: i\ntouches: [a]\n{YAML_BASE}"
    "invariants:\n  - id: u\n    description: d\n"
)


def _invariant(command: str = "pytest -q", inv_id: str = "i") -> Invariant:
    """Build an invariant, by default a valid one."""
    return Invariant(id=inv_id, description="d", command=command)


@pytest.mark.parametrize("line_break", ["\n", "\r", "\r\n", "\v", "\f", "\x85", "\u2028", "\u2029"])
@pytest.mark.parametrize("field", ["command", "inv_id"])
def test_ids_and_commands_must_be_single_line(field: str, line_break: str) -> None:
    """A line break would let one value pose as several lines of the contract a human approves."""
    forged = {field: f"true{line_break}Invariants: pytest -q"}
    with pytest.raises(ValidationError) as caught:
        _invariant(**forged)
    assert caught.value.errors()[0]["msg"] == f"Value error, {WAY_OUT}"


@pytest.mark.parametrize("field", ["command", "inv_id"])
def test_a_trailing_line_break_is_rejected_too(field: str) -> None:
    """An id that ends in a line break would still split the line it is printed on."""
    with pytest.raises(ValidationError, match="no trailing line break"):
        _invariant(**{field: "pytest -q\n"})


@pytest.mark.parametrize("block", [">\n      pytest -q\n      --cov\n", "|\n      pytest -q\n"])
def test_a_block_scalar_that_keeps_its_last_line_break_is_told_the_way_out(block: str) -> None:
    """`>` and `|` end the value with a line break the page does not show; the message names it."""
    refusal = f"s.yaml: invalid spec - invariants.0.command: Value error, {WAY_OUT}"
    with pytest.raises(SpecValidationError) as caught:
        parse_spec(f"{SPEC}    command: {block}", ".yaml", "s.yaml")
    assert str(caught.value) == refusal


@pytest.mark.parametrize(
    ("block", "command"),
    [
        (">-\n      pytest -q\n      --cov\n", "pytest -q --cov"),
        ("|-\n      pytest -q\n", "pytest -q"),
        ('"pytest -q"\n', "pytest -q"),
        ("pytest -q\n", "pytest -q"),
    ],
)
def test_every_way_out_the_message_names_parses(block: str, command: str) -> None:
    """A stripped block scalar, a quoted value and a plain one all load as the one line shown."""
    spec = parse_spec(f"{SPEC}    command: {block}", ".yaml", "s.yaml")
    assert spec.invariants[0].command == command
