"""spec_parser: YAML/TOML decoding and schema error reporting."""

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.infrastructure.spec_parser import SUPPORTED_SUFFIXES, parse_spec
from tests.builders import TOML_BASE, YAML_BASE

YAML = "id: demo\ntitle: T\nintent: I\ntouches: [a.py]\n" + YAML_BASE
TOML = 'id = "demo"\ntitle = "T"\nintent = "I"\ntouches = ["a.py"]\n' + TOML_BASE


@pytest.mark.parametrize(("text", "suffix"), [(YAML, ".yaml"), (YAML, ".YML"), (TOML, ".toml")])
def test_parses_supported_formats(text: str, suffix: str) -> None:
    """YAML (either suffix, any case) and TOML parse to the same spec."""
    assert parse_spec(text, suffix, "s").touches == ("a.py",)


def test_supported_suffixes() -> None:
    """The advertised formats match the loader table."""
    assert SUPPORTED_SUFFIXES == (".yaml", ".yml", ".toml")


def test_rejects_unknown_suffix() -> None:
    """Unknown formats are rejected with the list of supported ones."""
    with pytest.raises(SpecValidationError, match=r"unsupported spec format '\.json'"):
        parse_spec("{}", ".json", "s.json")


@pytest.mark.parametrize(("text", "suffix"), [("id: [unclosed", ".yaml"), ("id = ", ".toml")])
def test_malformed_documents(text: str, suffix: str) -> None:
    """Syntax errors in either format become SpecValidationError."""
    with pytest.raises(SpecValidationError, match=f"malformed {suffix}"):
        parse_spec(text, suffix, "s")


def test_schema_errors_name_fields() -> None:
    """Schema errors name the missing or invalid field."""
    with pytest.raises(SpecValidationError, match=r"s: invalid spec - .*touches: Field required"):
        parse_spec("id: demo\ntitle: T\nintent: I\n", ".yaml", "s")


@pytest.mark.parametrize(
    "text",
    [
        "id: x\ntitle: t\nintent: i\ntouches: [a]\ninvariants: []\ninvariants: []\n",
        "id: x\ntitle: t\nintent: i\ntouches: [a]\n"
        "policy: {require_tests: true, require_tests: false}\n",
        "id: x\ntitle: t\nintent: i\ntouches: [a]\ninvariants:\n  - {id: u, id: v}\n",
    ],
)
def test_duplicate_keys_are_rejected_at_any_depth(text: str) -> None:
    """A repeated key could silently override what a reviewer read, so it is malformed."""
    with pytest.raises(SpecValidationError, match="duplicate key"):
        parse_spec(text, ".yaml", "s")


def test_recursive_aliases_terminate() -> None:
    """A self-referencing alias is rejected by validation instead of looping forever."""
    with pytest.raises(SpecValidationError, match="invalid spec"):
        parse_spec("id: x\ntitle: t\nintent: i\ntouches: &a [*a]\n", ".yaml", "s")


@pytest.mark.parametrize("text", ["", "- just\n- a list\n", "42\n"])
def test_non_mapping_documents_are_invalid(text: str) -> None:
    """Empty files, lists and scalars are not specs."""
    with pytest.raises(SpecValidationError, match="invalid spec"):
        parse_spec(text, ".yaml", "s")
