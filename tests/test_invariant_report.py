"""The one-line description of an invariant run: status, command and quoted output."""

import pytest

from specguard.domain.models import Invariant
from specguard.domain.results import CommandResult
from specguard.rules.invariant_report import MAX_QUOTE_CHARS, describe, last_line

UNIT = Invariant(id="unit", description="d", command="uv run pytest -q")
RED, BOLD, GREEN, RESET = "\x1b[31m", "\x1b[1m", "\x1b[32m", "\x1b[0m"


@pytest.mark.parametrize(
    ("text", "line"),
    [
        ("", ""),
        (" \n\t\n", ""),
        ("first\nlast\n", "last"),
        ("2 failed, 10 passed in 0.12s\n\n  \n", "2 failed, 10 passed in 0.12s"),
        ("a\tb   c\n", "a b c"),
        (
            f"{RED}{BOLD}1 failed{RESET}, {GREEN}3 passed{RESET}{RED} in 0.12s{RESET}\n",
            "1 failed, 3 passed in 0.12s",
        ),
        ("summary\n\x1b[?25h\x1b[0m\n", "summary"),
        ("\x1b]0;window title\x07error: boom\n", "error: boom"),
        ("see \x1b]8;;https://example.test\x1b\\the log\x1b]8;;\x1b\\\n", "see the log"),
        ("done\x1b(B\x1b[m\n", "done"),
        ("be\x07ep\x00 \x1b\n", "beep"),
        ("x" * MAX_QUOTE_CHARS, "x" * MAX_QUOTE_CHARS),
        ("x" * 1_000_000, "x" * (MAX_QUOTE_CHARS - 3) + "..."),
    ],
)
def test_last_line_is_clean_bounded_and_says_something(text: str, line: str) -> None:
    """The last non-blank line survives without terminal control, folded and clipped."""
    assert last_line(text) == line
    assert MAX_QUOTE_CHARS == 200


@pytest.mark.parametrize(
    ("outcome", "description"),
    [
        (CommandResult(exit_code=0, stdout="808 passed\n"), "unit: exit 0 (uv run pytest -q)"),
        (CommandResult(exit_code=3), "unit: exit 3 (uv run pytest -q)"),
        (
            CommandResult(exit_code=1, stdout="2 failed, 10 passed\n", stderr="\n"),
            "unit: exit 1 (uv run pytest -q) - stdout: 2 failed, 10 passed",
        ),
        (
            CommandResult(exit_code=2, stderr="usage: pytest\nerror: no such option\n"),
            "unit: exit 2 (uv run pytest -q) - stderr: error: no such option",
        ),
        (
            CommandResult(exit_code=1, stdout="2 failed\n", stderr="warning: VIRTUAL_ENV\n"),
            "unit: exit 1 (uv run pytest -q) - stdout: 2 failed | stderr: warning: VIRTUAL_ENV",
        ),
        (CommandResult(exit_code=-11), "unit: killed by signal 11 (uv run pytest -q)"),
        (
            CommandResult(exit_code=-9, stderr="Killed\n"),
            "unit: killed by signal 9 (uv run pytest -q) - stderr: Killed",
        ),
        (
            CommandResult(exit_code=124, timed_out=True, stdout="tests/test_slow.py .."),
            "unit: timed out (uv run pytest -q) - stdout: tests/test_slow.py ..",
        ),
        (CommandResult(exit_code=124, timed_out=True), "unit: timed out (uv run pytest -q)"),
    ],
)
def test_describe_states_how_the_command_ended_and_quotes_failures(
    outcome: CommandResult, description: str
) -> None:
    """Success is stated bare; a failure quotes each stream that has a last line."""
    assert describe(UNIT, outcome) == description
