"""strict_yaml: a spec is plain data, so the parsed contract is the text a reviewer read."""

import pytest
import yaml

from specguard.domain.exceptions import SpecValidationError
from specguard.infrastructure.spec_parser import parse_spec
from specguard.infrastructure.strict_yaml import load_yaml

HEAD = "id: x\ntitle: t\nintent: i\n"


def test_plain_data_loads_unchanged() -> None:
    """Text, numbers, booleans, null, lists and mappings decode exactly as YAML defines them."""
    text = 'a: [1, 2.5, yes, ~, "2026-02-03", plain]\nb: {c: !!int 7}\nd: |\n  2026-02-03\n'
    data = {"a": [1, 2.5, True, None, "2026-02-03", "plain"], "b": {"c": 7}, "d": "2026-02-03\n"}
    assert load_yaml(text) == data


def test_an_empty_document_is_null() -> None:
    """A file with no content decodes to None and is left for validation to reject."""
    assert load_yaml("# only a comment\n") is None


@pytest.mark.parametrize(
    ("text", "tag", "line"),
    [
        ("invariants:\n  - id: u\n    command: !!binary cHl0ZXN0IC1x\n", "!!binary", 3),
        ("policy: {max_diff_lines: !!null 200}\n", "!!null", 1),
        ("touches: !!set {a.py, b.py}\n", "!!set", 1),
        ("touches: !!python/tuple [a.py]\n", "!!python/tuple", 1),
        ("id: x\n? !!binary dGl0bGU=\n: t\n", "!!binary", 2),
        ("title: !mine t\n", "!mine", 1),
        ("title: !!str 7\n", "!!str", 1),
    ],
)
def test_a_tag_that_changes_its_value_is_rejected(text: str, tag: str, line: int) -> None:
    """A tagged key or value parses into something other than the text it sits on."""
    with pytest.raises(yaml.YAMLError) as caught:
        load_yaml(text)
    assert str(caught.value) == f"the tag {tag} changes what this value is; remove it (line {line})"


@pytest.mark.parametrize(
    ("text", "value", "tag", "line"),
    [
        ("title: 2026-02-03\n", "2026-02-03", "!!timestamp", 1),
        ("id: x\ntitle: 2026-02-30\n", "2026-02-30", "!!timestamp", 2),
        ("policy:\n  <<: {require_tests: true}\n", "<<", "!!merge", 2),
    ],
)
def test_implied_types_beyond_the_plain_ones_are_rejected(
    text: str, value: str, tag: str, line: int
) -> None:
    """An unquoted date or a merge key is not text, however much it looks like it."""
    with pytest.raises(yaml.YAMLError) as caught:
        load_yaml(text)
    assert str(caught.value) == (
        f"'{value}' is read as {tag}, which a spec cannot hold; quote it (line {line})"
    )


def test_a_hidden_command_is_malformed_not_executed() -> None:
    """The command line that a `!!binary` scalar decodes to never reaches validation."""
    hidden = "touches: [a]\ninvariants:\n  - {id: u, description: d, command: !!binary cHl0ZXN0}\n"
    with pytest.raises(SpecValidationError) as caught:
        parse_spec(HEAD + hidden, ".yaml", "s.yaml")
    assert str(caught.value) == (
        "s.yaml: malformed .yaml - the tag !!binary changes what this value is; remove it (line 6)"
    )


@pytest.mark.parametrize(
    ("text", "key", "line"),
    [
        ("touches: [a]\ninvariants: []\ninvariants: []\n", "invariants", 3),
        ("id: x\npolicy: {require_tests: true, require_tests: false}\n", "require_tests", 2),
        ("invariants:\n  - id: u\n    id: v\n", "id", 3),
    ],
)
def test_duplicate_keys_are_rejected_at_any_depth(text: str, key: str, line: int) -> None:
    """A repeated key could silently override what a reviewer read, so it is malformed."""
    with pytest.raises(yaml.YAMLError) as caught:
        load_yaml(text)
    assert str(caught.value) == f"duplicate key '{key}' (line {line})"


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("a: 1\na: 2\nb: !!set {c}\n", r"duplicate key 'a' \(line 2\)"),
        ("a: !!binary eA==\nb: 1\nb: 2\n", r"the tag !!binary changes .* \(line 1\)"),
        ("a: 2026-01-01\nb: {c: 1}\nb: 2\n", r"'2026-01-01' is read as !!timestamp, .* \(line 1\)"),
        ("x:\n  a: !!set {q}\n  b: 1\n  b: 2\n", r"the tag !!set changes .* \(line 2\)"),
        ("b: 1\nb: !!set {q}\n", r"duplicate key 'b' \(line 2\)"),
    ],
)
def test_the_first_problem_in_the_file_is_the_one_reported(text: str, problem: str) -> None:
    """All problems are found before one is raised, so a duplicate key hides no earlier tag."""
    with pytest.raises(yaml.YAMLError, match=f"^{problem}$"):
        load_yaml(text)
