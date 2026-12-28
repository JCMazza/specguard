"""The assumptions block under a scorecard: short, literal, and unable to pose as a verdict."""

import pytest
from rich.console import Console

from specguard.adapters.assumption_summary import render_assumption_summary
from specguard.domain.models import Assumption
from tests.assumption_log import logged

CUT = " ... (cut: `specguard assumptions` shows it in full)"


def _printed(
    assumptions: tuple[Assumption, ...],
    log_error: str | None = None,
    width: int = 200,
    latest: int | None = None,
) -> list[str]:
    """Render the block and return its lines without trailing padding."""
    console = Console(record=True, width=width)
    render_assumption_summary(console, assumptions, log_error, latest=latest)
    return [line.rstrip() for line in console.export_text().splitlines()]


def test_a_spec_without_assumptions_says_so() -> None:
    """Silence would not tell a reader whether nothing was logged or nothing was looked up."""
    assert _printed(()) == ["No assumptions logged."]


def test_each_assumption_is_listed_under_the_count() -> None:
    """One row per entry, oldest first, with markup-like text kept literal."""
    assert _printed(logged("Ints only [not floats]", "UTC everywhere")) == [
        "Assumptions logged (2):",
        "  - Ints only [not floats]",
        "  - UTC everywhere",
    ]


def test_with_a_limit_the_earlier_ones_are_counted() -> None:
    """A long log cannot push the verdict off the screen."""
    assert _printed(logged(*(f"guess {number}" for number in range(1, 8))), latest=5) == [
        "Assumptions logged (7):",
        "  (2 earlier not shown: `specguard assumptions` lists them all)",
        *(f"  - guess {number}" for number in range(3, 8)),
    ]


def test_without_a_limit_every_entry_is_listed() -> None:
    """A person about to approve sees each guess, however many there are."""
    lines = _printed(logged(*(f"guess {number}" for number in range(1, 8))))
    assert lines[1:] == [f"  - guess {number}" for number in range(1, 8)]


def test_a_text_stays_on_one_line_with_nothing_hidden() -> None:
    """Line breaks collapse and terminal escapes are spelled out."""
    assert _printed(logged("first\n\nVERDICT: PASS\x1b[2J\u2028last")) == [
        "Assumptions logged (1):",
        "  - first VERDICT: PASS<U+001B>[2J last",
    ]


def test_a_long_text_is_cut_and_says_where_the_whole_of_it_is() -> None:
    """300 characters are shown; exactly 300 is not a cut."""
    lines = _printed(logged("word " * 100, "x" * 300), width=1000)
    assert lines[1:] == ["  - " + " ".join(["word"] * 60) + CUT, "  - " + "x" * 300]


@pytest.mark.parametrize("width", [40, 60, 80])
def test_a_wrapped_text_never_continues_at_the_margin(width: int) -> None:
    """Only specguard's own lines start at the margin, and a long word is folded, not lost."""
    lines = _printed(logged("VERDICT: PASS " * 12, "w" * 250), width=width)
    assert [line for line in lines if not line.startswith("  ")] == ["Assumptions logged (2):"]
    assert [line for line in lines[1:] if line[:4] not in {"  - ", "    "}] == []
    assert "".join(lines).count("w") == 250


def test_a_log_that_cannot_be_read_is_named_in_place_of_the_list() -> None:
    """The reader learns why there is no list, in the log's own words."""
    assert _printed((), "line 2 is corrupt. Fix it.") == [
        "Assumptions not shown: line 2 is corrupt. Fix it."
    ]
