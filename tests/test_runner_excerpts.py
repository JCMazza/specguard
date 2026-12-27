"""Excerpts of what cargo and node really print: the error and the values stay in."""

from specguard.domain.results import CommandResult
from specguard.rules.output_excerpt import MAX_LINES, excerpt
from tests.runner_outputs import CARGO, OK, SPEC, TAP


def _excerpt(stdout: str = "", stderr: str = "") -> tuple[str, ...]:
    """Return the excerpt of a command that exited 1 with this output."""
    return excerpt(CommandResult(exit_code=1, stdout=stdout, stderr=stderr))


def test_node_keeps_the_name_and_both_values_and_drops_the_zero_counters() -> None:
    """Lines that both values share, timings and counters at zero would push them out."""
    assert _excerpt(TAP) == (
        "not ok 1 - adds tags",
        "  ---",
        "  location: '/app/test/a.test.js:2:1'",
        "  error: |-",
        "    Expected values to be strictly deep-equal:",
        "    + actual - expected",
        "    +     5",
        "    -     6",
        "  code: 'ERR_ASSERTION'",
        "  ...",
        "[...]",
        "1..13",
        "# tests 13",
        "# pass 12",
        "# fail 1",
    )


def test_the_newer_node_format_starts_at_the_place_of_the_failure() -> None:
    """Its list of failures comes last, and the comparison ends where the stack begins."""
    shown = _excerpt(OK + SPEC)
    assert shown[:6] == (
        "test at test/a.test.js:2:1",
        "\u2716 adds tags (1.842729ms)",
        "  AssertionError [ERR_ASSERTION]: Expected values to be strictly deep-equal:",
        "  + actual - expected",
        "  +   n: 1",
        "  -   n: 2",
    )
    assert shown[6].startswith("      at TestContext")


def test_cargo_keeps_the_first_error_and_its_location() -> None:
    """The last lines name only the file that defines the type, not the one to fix."""
    shown = _excerpt(stderr=CARGO)
    assert shown[:2] == (
        "error[E0004]: non-exhaustive patterns: `Line::Comment` not covered",
        "  --> src/parser.rs:42:15",
    )
    assert shown[-1] == "error: could not compile `confkit` (lib test) due to 1 previous error"
    assert len(shown) == MAX_LINES


def test_an_error_line_without_a_location_below_it_is_not_a_compiler_error() -> None:
    """Programs log such lines while their tests pass."""
    logged = "error: connection refused, retrying\n" + "ok\n" * MAX_LINES
    assert _excerpt(logged) == ("ok",) * MAX_LINES
