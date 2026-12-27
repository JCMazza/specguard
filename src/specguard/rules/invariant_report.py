"""Describes what an invariant command did, for the scorecard."""

from specguard.domain.models import Invariant
from specguard.domain.results import CommandResult
from specguard.rules.output_excerpt import excerpt
from specguard.rules.result import clipped

# Room for the invariant's id, a clipped command and a full excerpt of its output.
MAX_REPORT_CHARS = 3_000


def _status(outcome: CommandResult) -> str:
    """Say how the command ended: timed out, killed by a signal, or with an exit code."""
    if outcome.timed_out:
        return "timed out"
    # POSIX reports death by signal N as -N; a Windows exit code is never negative.
    if outcome.exit_code < 0:
        return f"killed by signal {-outcome.exit_code}"
    return f"exit {outcome.exit_code}"


def describe(invariant: Invariant, outcome: CommandResult) -> str:
    """Describe one invariant run: its id, how it ended and its command.

    A run that did not succeed carries an excerpt of its output, indented below.
    """
    heading = f"{invariant.id}: {_status(outcome)} ({clipped(invariant.command)})"
    return heading if outcome.ok else "\n    ".join([heading, *excerpt(outcome)])
