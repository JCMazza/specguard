"""The few lines of a failed command's output that are most likely to say what broke."""

import re

from specguard.domain.results import CommandResult

# Lines of an excerpt, and characters of one line. Together they bound what one failed
# command adds to a report that an agent reads whole.
MAX_LINES = 15
MAX_LINE_CHARS = 160
# When the failure is named above the last lines: lines shown from there, enough for the
# values node compares, then a gap marker and the closing lines with the runner's totals.
_FROM_FAILURE = 10
_GAP = "[...]"
_CLOSING = MAX_LINES - _FROM_FAILURE - 1

# In order: window titles and hyperlinks (OSC) up to their BEL or ST terminator, colour and
# cursor sequences (CSI), and the short ones that select a character set or reset a terminal.
_ESCAPES = re.compile(
    r"\x1b\][^\x07\x1b\n]*(?:\x07|\x1b\\)?|\x1b\[[0-?]*[ -/]*[@-~]|\x1b[ -/]*[0-~]"
)
# What is left of them, and every other character that moves a cursor or rings a bell.
_CONTROL = re.compile(r"[\x00-\x08\x0e-\x1b\x7f-\x9f]")
# How test runners head a failure: TAP (node), go test, then pytest, jest and vitest, and a
# Rust panic. A bare "error" is left out: passing tests log it too.
_NAMES_FAILURE = re.compile(r"^\s*(?:not ok|--- FAIL|FAIL(?:ED)?)\b|\bpanicked at\b")


def _readable(text: str) -> list[str]:
    """Return the lines of text that hold something, without control codes or loose ends."""
    lines = (
        _CONTROL.sub("", line).expandtabs().rstrip() for line in _ESCAPES.sub("", text).splitlines()
    )
    return [line for line in lines if line]


def _clipped(line: str) -> str:
    """Return line, cut at MAX_LINE_CHARS."""
    return line if len(line) <= MAX_LINE_CHARS else f"{line[:MAX_LINE_CHARS]}..."


def excerpt(outcome: CommandResult) -> tuple[str, ...]:
    """Return at most MAX_LINES lines of what the command printed, blank lines left out.

    Both streams are read, standard output first: jest reports failures on stderr while
    `npm test` writes its heading to stdout. The last lines are chosen unless they miss
    the first line that names a failure, as in `node --test`, where every later passing
    test and the totals follow it. Then the excerpt starts there and ends with the last
    few lines.
    """
    lines = _readable(outcome.stdout) + _readable(outcome.stderr)
    tail = len(lines) - MAX_LINES
    failure = next((n for n, line in enumerate(lines) if _NAMES_FAILURE.search(line)), tail)
    if failure < tail:
        chosen = [*lines[failure : failure + _FROM_FAILURE], _GAP, *lines[-_CLOSING:]]
    else:
        chosen = lines[-MAX_LINES:]
    return tuple(_clipped(line) for line in chosen)
