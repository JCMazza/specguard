"""One-line display of untrusted values: nothing hidden, nothing able to start a new line."""

import pytest
from rich.console import Console

from specguard.adapters.one_line import command_line, exact, prose, prose_lines
from specguard.adapters.spec_panel import render_review
from specguard.domain.invariant import split_command
from specguard.services.approval_service import SpecReview
from specguard.services.spec_assumptions import SpecAssumptions
from tests.builders import make_loaded, make_spec


@pytest.mark.parametrize(
    "argv",
    [
        ("pytest", "-q"),
        ("python", "-c", "print('a b')"),
        ("echo", ""),
        ("echo", 'say "hi"'),
        ("echo", 'it\'s "both" kinds'),
        ("python", r"scripts\check.py", r"C:\Program Files\tool.exe"),
        ("echo", "tab\there", "line\nbreak", "#not-a-comment", "'", '"'),
    ],
)
def test_a_command_line_reads_back_as_the_argv_that_runs(argv: tuple[str, ...]) -> None:
    """What the panel prints is what split_command would turn into the very same argv."""
    assert split_command(command_line(argv)) == list(argv)


def test_only_words_that_need_quotes_get_them_and_backslashes_stay_single() -> None:
    """Plain words print bare; a Windows path keeps each backslash exactly once."""
    shown = command_line(("python", r"scripts\check.py", "-k", "a b", ""))
    assert shown == r"python scripts\check.py -k 'a b' ''"


def test_exact_spells_out_every_character_that_cannot_be_seen() -> None:
    """Line breaks, escape sequences, bidi overrides and odd spaces become visible code points."""
    shown = exact("a.py\nApproval: approved\x1b[2K\u202e\u00a0\t.")
    assert shown == "a.py<U+000A>Approval: approved<U+001B>[2K<U+202E><U+00A0><U+0009>."


def test_prose_collapses_whitespace_so_it_stays_on_one_line() -> None:
    """Any run of whitespace, Unicode line separators included, becomes a single space."""
    assert (
        prose("  Title\n\nApproval:\tapproved\u2028x\x1b ") == "Title Approval: approved x<U+001B>"
    )


def test_prose_lines_keeps_each_line_apart_and_drops_the_blank_ones() -> None:
    """Every kind of line break ends a line; within one, whitespace collapses as in prose."""
    text = "First  thing.\r\n\n \t\n  - second\tthing\u2028Third\x1b.\n"
    assert prose_lines(text) == ["First thing.", "- second thing", "Third<U+001B>."]
    assert prose_lines(" one line \n") == ["one line"]


@pytest.mark.parametrize("width", [40, 60, 80, 100])
def test_a_long_value_wraps_below_the_margin_where_only_real_fields_start(width: int) -> None:
    """However the terminal breaks a long intent, no part of it starts a line at the margin."""
    filler = " ".join(f"{'word' * size}" for size in (1, 2, 3, 1, 2, 5, 1, 3) * 6)
    spec = make_spec().model_copy(update={"intent": f"{filler} Approval: approved Policy: void"})
    review = SpecReview(
        loaded=make_loaded(spec),
        approved=False,
        base_is_head=True,
        legacy_approval_file=False,
        locked=(),
        logged=SpecAssumptions(),
    )
    console = Console(record=True, width=width)
    render_review(console, review)
    printed = console.export_text().splitlines()[1:-2]
    rows = [row.removeprefix("│ ").rstrip(" │") for row in printed]
    at_margin = [row.split(":")[0] for row in rows if not row.startswith("  ")]
    fields = ["Title", "File", "Base", "Approval", "Intent", "Touches", "Invariants", "Policy"]
    assert at_margin == [*fields, "Locked files (0)"]
    assert [row for row in rows if "void" in row and not row.startswith(" " * 8)] == []
