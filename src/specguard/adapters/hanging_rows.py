"""Break one line of the review panel into rows: the first at the margin, the rest hanging."""

import re
from itertools import accumulate

from rich.cells import cell_len

# A word together with the spaces before it, so a row keeps the line's own spacing.
_WORD = re.compile(r"\s*\S+")


def _fitting(text: str, cells: int) -> int:
    """Return how many leading characters of text fit in that many terminal cells."""
    return sum(used <= cells for used in accumulate(cell_len(char) for char in text))


def _share(word: str, row: str, room: int, movable: bool) -> int:
    """Return how many characters of word go on row, which has room cells left.

    A word that fits goes there whole. One that does not is either moved whole to the
    next row or cut where this row ends; an empty row takes a character in any case, so
    a row too narrow for one still makes progress.
    """
    if cell_len(word) <= room:
        return len(word)
    if movable:
        return 0
    return max(_fitting(word, room), 0 if row else 1)


def hanging_rows(line: str, width: int, hang: int) -> list[str]:
    """Split line into rows of at most width cells, all but the first narrower by hang.

    The caller indents the later rows by hang. A word leaves a row for the next only if
    it fits there whole and the row would keep more than the line's first word (its
    bullet or label); otherwise it is cut at the row's end. So a long path starts
    beside its bullet, never on a row of its own under a bare one.
    """
    narrow = max(width - hang, 1)
    rows = [""]
    for word in _WORD.findall(line):
        rest: str = word
        while rest:
            first = len(rows) == 1
            room = (width if first else narrow) - cell_len(rows[-1])
            begun = len(rows[-1].split()) >= (2 if first else 1)
            taken = _share(rest, rows[-1], room, begun and cell_len(rest.lstrip()) <= narrow)
            rows[-1] += rest[:taken]
            rest = rest[taken:].lstrip()
            if rest:
                rows.append("")
    return [row.rstrip() for row in rows]
