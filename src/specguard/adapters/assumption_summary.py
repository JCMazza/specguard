"""The assumptions block under a scorecard or a review panel: how many, and the latest few.

It is a reminder beside something else, so it stays short and each entry takes one
line. `specguard assumptions` prints every entry in full.
"""

from collections.abc import Sequence

from rich.console import Console
from rich.table import Table
from rich.text import Text

from specguard.adapters.one_line import exact
from specguard.domain.models import Assumption

# Entries listed; earlier ones are only counted, so that a long log cannot push what
# the block accompanies off the screen.
_LATEST = 5
# Characters of one text that are shown.
_TEXT_CHARS = 300
_CUT = " ... (cut: `specguard assumptions` shows it in full)"
_EARLIER = "  ({count} earlier not shown: `specguard assumptions` lists them all)"


def _one_line(text: str) -> Text:
    """Return text on one line, invisible characters spelled out, cut at _TEXT_CHARS."""
    line = " ".join(text.split())
    if len(line) <= _TEXT_CHARS:
        return Text(exact(line))
    return Text(exact(line[:_TEXT_CHARS].rstrip()) + _CUT)


def _latest(assumptions: Sequence[Assumption]) -> Table:
    """Lay out the latest entries, one to a row.

    In a grid a wrapped text continues under its own first row, never at the margin,
    where a reader expects only specguard's own lines.
    """
    rows = Table.grid(padding=(0, 1))
    rows.add_column()
    # Folded, not shortened: a word wider than the terminal must still be shown whole.
    rows.add_column(overflow="fold")
    for item in assumptions[-_LATEST:]:
        rows.add_row("  -", _one_line(item.text))
    return rows


def render_assumption_summary(
    console: Console, assumptions: Sequence[Assumption], log_error: str | None
) -> None:
    """Print how many assumptions a spec has and the latest of them, or why none is shown.

    Args:
        console: Where to print.
        assumptions: The spec's assumptions, oldest first.
        log_error: Why the log could not be read, when it could not.
    """
    if log_error is not None:
        console.print(Text(f"Assumptions not shown: {exact(log_error)}"))
        return
    if not assumptions:
        console.print(Text("No assumptions logged."))
        return
    console.print(Text(f"Assumptions logged ({len(assumptions)}):"))
    earlier = len(assumptions) - _LATEST
    if earlier > 0:
        console.print(Text(_EARLIER.format(count=earlier)))
    console.print(_latest(assumptions))
