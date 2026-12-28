"""The assumptions block under a scorecard or a review panel: how many, and what they say.

It is a reminder beside something else, so each entry takes one line, and a scorecard
lists only the latest. A person about to approve is shown all of them.
`specguard assumptions` prints every entry in full.
"""

from collections.abc import Sequence

from rich.console import Console
from rich.table import Table
from rich.text import Text

from specguard.adapters.one_line import exact
from specguard.domain.models import Assumption

# Entries listed under a scorecard; earlier ones are only counted, so that a long log
# cannot push the gates off the screen.
LATEST = 5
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


def _rows(assumptions: Sequence[Assumption]) -> Table:
    """Lay out the entries, one to a row.

    In a grid a wrapped text continues under its own first row, never at the margin,
    where a reader expects only specguard's own lines.
    """
    rows = Table.grid(padding=(0, 1))
    rows.add_column()
    # Folded, not shortened: a word wider than the terminal must still be shown whole.
    rows.add_column(overflow="fold")
    for item in assumptions:
        rows.add_row("  -", _one_line(item.text))
    return rows


def render_assumption_summary(
    console: Console,
    assumptions: Sequence[Assumption],
    log_error: str | None,
    *,
    latest: int | None = None,
) -> None:
    """Print how many assumptions a spec has and what they say, or log_error if it has one.

    They come oldest first. With latest, only that many are listed, the last ones.
    """
    if log_error is not None:
        console.print(Text(f"Assumptions not shown: {exact(log_error)}"))
        return
    if not assumptions:
        console.print(Text("No assumptions logged."))
        return
    console.print(Text(f"Assumptions logged ({len(assumptions)}):"))
    earlier = 0 if latest is None else max(len(assumptions) - latest, 0)
    if earlier:
        console.print(Text(_EARLIER.format(count=earlier)))
    console.print(_rows(assumptions[earlier:]))
