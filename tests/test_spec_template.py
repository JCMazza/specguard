"""The YAML that init writes: readable by a person, and loaded back as the same contract."""

import itertools

import pytest

from specguard.domain.models import AtomicSpec
from specguard.domain.policy import Policy
from specguard.infrastructure.spec_parser import parse_spec
from specguard.services.spec_template import render_spec_yaml
from tests.builders import make_spec

PROSE = 'Refunds: a "late" one is refused # not queued  \n\n  - stays: indented\nlast line '
FRAGMENTS = ("a", " ", "\n", "#", ":", '"', "-", "\\", "\t", "\r", "\u2028")


def _with_intent(intent: str) -> AtomicSpec:
    """Build a valid spec that carries intent verbatim."""
    return make_spec().model_copy(update={"intent": intent})


def _reloaded(spec: AtomicSpec) -> AtomicSpec:
    """Render spec the way init writes it and parse that text back."""
    return parse_spec(render_spec_yaml(spec, 50), ".yaml", "rendered")


def test_a_multi_line_intent_is_written_one_real_line_per_line() -> None:
    """Each line of the intent is a line of the file, unescaped, and the text loads back."""
    spec = _with_intent(PROSE)
    lines = render_spec_yaml(spec, 50).splitlines()
    start = lines.index("intent: |-")
    assert lines[start + 1 : start + 6] == [
        '  Refunds: a "late" one is refused # not queued  ',
        "",
        "    - stays: indented",
        "  last line ",
        "touches:",
    ]
    assert _reloaded(spec) == spec


def test_a_single_line_intent_stays_on_its_quoted_line() -> None:
    """Without a line break there is nothing to unfold, so the scalar stays quoted."""
    spec = _with_intent('One line: "quoted" # kept')
    assert 'intent: "One line: \\"quoted\\" # kept"' in render_spec_yaml(spec, 50).splitlines()
    assert _reloaded(spec) == spec


@pytest.mark.parametrize(
    "intent",
    [" starts with a space\nb", "\nstarts with a break", "ends with a break\n", "a\n \t\n", "a\n "],
)
def test_an_intent_a_block_cannot_carry_exactly_stays_quoted(intent: str) -> None:
    """Text whose edges a block scalar would trim is written quoted instead, and survives."""
    spec = _with_intent(intent)
    assert "intent: |-" not in render_spec_yaml(spec, 50)
    assert _reloaded(spec) == spec


def test_every_small_intent_survives_the_round_trip() -> None:
    """Quotes, colons, hashes, tabs, breaks and trailing spaces in any order load back intact."""
    texts = (
        "".join(parts) for size in (2, 3) for parts in itertools.product(FRAGMENTS, repeat=size)
    )
    changed = [text for text in texts if _reloaded(_with_intent(text)).intent != text]
    assert changed == []


def test_a_spec_without_invariants_renders_an_empty_list_and_loads_back() -> None:
    """No invariants is written as `invariants: []`, never as a null the parser rejects."""
    spec = make_spec()
    assert "invariants: []" in render_spec_yaml(spec, 50).splitlines()
    assert _reloaded(spec) == spec


@pytest.mark.parametrize(("strict", "shown"), [(False, "false"), (True, "true")])
def test_strict_scope_is_written_where_an_author_will_find_it(strict: bool, shown: str) -> None:
    """Every new spec shows the knob with its value and what `true` means, and loads back."""
    spec = make_spec().model_copy(update={"policy": Policy(strict_scope=strict)})
    line = f"  strict_scope: {shown}  # true = a change outside touches fails"
    assert line in render_spec_yaml(spec, 50).splitlines()
    assert _reloaded(spec) == spec
