"""One-line descriptions of what an invariant command did, for the scorecard."""

import re

from specguard.domain.models import Invariant
from specguard.domain.results import CommandResult

MAX_QUOTE_CHARS = 200

# In order: an OSC string up to its BEL or ST terminator, a CSI sequence (colours, cursor
# moves), and the short sequences that select a character set or reset the terminal.
_ESCAPE_SEQUENCE = re.compile(
    r"\x1b\][^\x07\x1b\n]*(?:\x07|\x1b\\)?|\x1b\[[0-?]*[ -/]*[@-~]|\x1b[ -/]*[0-~]"
)
_CONTROL = re.compile(r"[\x00-\x08\x0e-\x1b\x7f-\x9f]")


def _clip(line: str) -> str:
    """Shorten line to MAX_QUOTE_CHARS, marking the cut."""
    return line if len(line) <= MAX_QUOTE_CHARS else f"{line[: MAX_QUOTE_CHARS - 3]}..."


def last_line(text: str) -> str:
    """Return the last line of command output that says something, or '' if none does.

    Terminal escape sequences and control characters are removed and whitespace is
    folded, so the result is one printable line of at most MAX_QUOTE_CHARS characters.
    """
    for line in reversed(_ESCAPE_SEQUENCE.sub("", text).splitlines()):
        words = _CONTROL.sub("", line).split()
        if words:
            return _clip(" ".join(words))
    return ""


def _status(outcome: CommandResult) -> str:
    """Say how the command ended: timed out, killed by a signal, or with an exit code."""
    if outcome.timed_out:
        return "timed out"
    # POSIX reports death by signal N as -N; a Windows exit code is never negative.
    if outcome.exit_code < 0:
        return f"killed by signal {-outcome.exit_code}"
    return f"exit {outcome.exit_code}"


def describe(invariant: Invariant, outcome: CommandResult) -> str:
    """Describe one invariant run on one line: its id, how it ended and its command.

    A run that did not succeed also quotes the last line of stdout and of stderr, each
    labelled: which stream holds the error depends on the tool (a test summary goes to
    stdout, a compiler error to stderr), and an unrelated warning may fill the other.
    """
    summary = f"{invariant.id}: {_status(outcome)} ({invariant.command})"
    if outcome.ok:
        return summary
    streams = (("stdout", outcome.stdout), ("stderr", outcome.stderr))
    quotes = [f"{name}: {line}" for name, text in streams if (line := last_line(text))]
    return f"{summary} - {' | '.join(quotes)}" if quotes else summary
