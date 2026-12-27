"""Untrusted text on its way to a terminal or a log: nothing invisible survives."""

import io
import logging

import pytest
from rich.console import Console

from specguard.adapters.assumption_summary import render_assumption_summary
from specguard.adapters.formatters import plain, render_error
from specguard.adapters.logging_setup import PACKAGE_LOGGER, configure_logging

# Reads as `python check.py` on a bidi-aware terminal; the file that runs is named otherwise.
REORDERED = "python \u202eyp.kcehc"
INVISIBLE = [
    "\x1b[2J",  # terminal escape: only the ESC itself is a control character
    "\u202e",  # right-to-left override
    "\u2066",  # left-to-right isolate
    "\u200b",  # zero-width space
    "\u200d",  # zero-width joiner
    "\ufeff",  # byte-order mark, a zero-width no-break space
    "\u00ad",  # soft hyphen
    "\u2028",  # line separator
    "\U000e0041",  # tag character
    "\x9b",  # C1 control sequence introducer
]


@pytest.mark.parametrize("character", INVISIBLE)
def test_no_character_that_draws_nothing_reaches_the_display(character: str) -> None:
    """Controls and Unicode format characters are dropped; what is left reads as written."""
    shown = plain(f"check{character}.py").plain
    assert shown == ("check[2J.py" if character.startswith("\x1b") else "check.py")


def test_what_can_be_seen_is_kept_as_written() -> None:
    """Line breaks, tabs, accents, other scripts and emoji all pass through untouched."""
    visible = "a\tb\nnaïve → 日本語 😀 [bold]x[/]"
    assert plain(visible).plain == visible
    assert plain(REORDERED).plain == "python yp.kcehc"


def test_an_error_line_shows_the_command_that_would_really_run() -> None:
    """The bidi override is gone, so the terminal cannot show the name in another order."""
    out = io.StringIO()
    render_error(Console(file=out, width=200), ValueError(f"Cannot run {REORDERED}"))
    assert out.getvalue() == "error: Cannot run python yp.kcehc\n"


@pytest.mark.parametrize("rich", [True, False])
def test_log_lines_are_stripped_the_same_way(
    rich: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    """A path or command in a log message may come from a spec an agent wrote."""
    configure_logging(logging.WARNING, rich=rich)
    logging.getLogger(PACKAGE_LOGGER).warning("Command timed out: %s\x1b]0;owned\x07", REORDERED)
    logged = capsys.readouterr().err
    assert "Command timed out: python yp.kcehc]0;owned" in logged
    assert not {"\x1b", "\x07", "\u202e"} & set(logged)


def test_the_reason_a_log_is_not_shown_is_spelled_out_like_the_entries_it_replaces() -> None:
    """The reason quotes a path, and a directory name may hold an escape sequence."""
    console = Console(record=True, width=200)
    render_assumption_summary(console, [], "'/repo\x1b[2J/.specguard' is unreadable.")
    assert console.export_text() == (
        "Assumptions not shown: '/repo<U+001B>[2J/.specguard' is unreadable.\n"
    )
