"""spec_parser: YAML/TOML decoding and schema error reporting."""

from pathlib import Path

import pytest

from specguard.adapters.cli_support import EXIT_ERROR
from specguard.domain.exceptions import SpecValidationError
from specguard.infrastructure.spec_parser import SUPPORTED_SUFFIXES, parse_spec
from tests.builders import TOML_BASE, YAML_BASE
from tests.cli_helpers import run_cli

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


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (
            "id: x\ntouches: [a.py\n",
            "while parsing a flow sequence (line 2), "
            "expected ',' or ']', but got '<stream end>' (line 3)",
        ),
        ("id: x\n title: t\n", "mapping values are not allowed here (line 2)"),
        (
            "id: x\ntitle: 'open\n",
            "while scanning a quoted scalar (line 2), found unexpected end of stream (line 3)",
        ),
        (
            "id: x\n---\nid: y\n",
            "expected a single document in the stream (line 1), "
            "but found another document (line 2)",
        ),
        ("id: x\ninvariants: []\ninvariants: []\n", "duplicate key 'invariants' (line 3)"),
        ("id: x\ntitle: 0x_\n", "invalid literal for int() with base 16: ''"),
        ("touches: " + "[" * 2000 + "]" * 2000, "the document is nested too deeply"),
    ],
)
def test_malformed_yaml_is_one_line(text: str, reason: str) -> None:
    """A syntax error keeps PyYAML's wording and both line numbers and drops its multi-line dump."""
    with pytest.raises(SpecValidationError) as caught:
        parse_spec(text, ".yaml", "s.yaml")
    assert str(caught.value) == f"s.yaml: malformed .yaml - {reason}"


@pytest.mark.parametrize(
    ("text", "suffix"),
    [("id = ", ".toml"), ('id = "x"\ntitle = \n', ".toml"), ("id: x\ntitle: \x07\n", ".yaml")],
)
def test_messages_without_a_yaml_line_number_are_one_line_too(text: str, suffix: str) -> None:
    """TOML errors and unreadable characters carry their own position; whitespace is collapsed."""
    with pytest.raises(SpecValidationError, match=rf"^s: malformed {suffix} - \S.*$") as caught:
        parse_spec(text, suffix, "s")
    assert "\n" not in str(caught.value)


def test_validation_errors_are_not_reported_as_malformed() -> None:
    """Pydantic's error is a ValueError too, so decoding and validating are separate steps."""
    with pytest.raises(
        SpecValidationError, match=r"^s: invalid spec - touches\.0: Input should be"
    ):
        parse_spec("id: x\ntitle: t\nintent: i\ntouches: [7]\n", ".yaml", "s")


@pytest.mark.parametrize("text", ["id: [unclosed", "id: x\ntitle: 0x_\n", "a: " + "[" * 2000])
def test_the_cli_prints_one_error_line_and_no_traceback(git_repo: Path, text: str) -> None:
    """`use` on an unreadable spec exits 2 with a single `error:` line that names the file."""
    (git_repo / "bad.spec.yaml").write_text(text, encoding="utf-8")
    code, out = run_cli(git_repo, "use", "bad.spec.yaml")
    assert code == EXIT_ERROR
    assert out.startswith("error: bad.spec.yaml: malformed .yaml - ")
    assert len(out.splitlines()) == 1


def test_schema_errors_name_fields() -> None:
    """Schema errors name the missing or invalid field."""
    with pytest.raises(SpecValidationError, match=r"s: invalid spec - .*touches: Field required"):
        parse_spec("id: demo\ntitle: T\nintent: I\n", ".yaml", "s")


def test_recursive_aliases_terminate() -> None:
    """A self-referencing alias is rejected by validation instead of looping forever."""
    with pytest.raises(SpecValidationError, match="invalid spec"):
        parse_spec("id: x\ntitle: t\nintent: i\ntouches: &a [*a]\n", ".yaml", "s")


@pytest.mark.parametrize("text", ["", "- just\n- a list\n", "42\n"])
def test_non_mapping_documents_are_invalid(text: str) -> None:
    """Empty files, lists and scalars are not specs."""
    with pytest.raises(SpecValidationError, match="invalid spec"):
        parse_spec(text, ".yaml", "s")
