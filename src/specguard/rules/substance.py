"""How much of an edit is work: one line-level text rule for the gates that compare with the base.

No language is parsed. A comment counts as one only where its line shows it without doubt;
whatever the rule cannot judge (a comment after a quoted string, a docstring) is code.
"""

import posixpath
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import StrEnum

from specguard.domain.conventions import CODE_SUFFIXES

_QUOTE = re.compile(r"""["'`]""")


class Extent(StrEnum):
    """What an edit changed. The value of all but WORK words a finding."""

    LAYOUT = "only blank lines or whitespace changed"
    COMMENTS = "only comments changed"
    SPACING = "only spacing changed"
    WORK = "work"


# Extents that may be the whole task, a documentation fix or a re-indented block, and may not.
COSMETIC = frozenset({Extent.COMMENTS, Extent.SPACING})


@dataclass(frozen=True)
class _Syntax:
    """What a line of one language shows without a parser.

    Attributes:
        comment: Finds the marker of a line comment, at the start of the line or after a
            space; None when the format has none.
        block: Whether a line that starts with /* opens a comment.
        indented: Whether indentation has a meaning, so that changing it is an edit.
    """

    comment: re.Pattern[str] | None = None
    block: bool = False
    indented: bool = True


_HASH = _Syntax(comment=re.compile(r"(?:^|\s)#"))
_SLASH = _Syntax(comment=re.compile(r"(?:^|\s)//"), block=True, indented=False)
_HASH_SUFFIXES = (".py", ".pyi", ".rb", ".sh", ".bash", ".yaml", ".yml", ".toml")
# A code suffix not listed above belongs to a language with // and /* */.
_SYNTAX: dict[str, _Syntax] = {
    **dict.fromkeys(CODE_SUFFIXES, _SLASH),
    **dict.fromkeys(_HASH_SUFFIXES, _HASH),
}
# Any other file, prose above all, has no comments that could be told from its text.
_TEXT = _Syntax()


def _syntax(path: str) -> _Syntax:
    """Return what is known about the language path is written in."""
    return _SYNTAX.get(posixpath.splitext(path)[1].lower(), _TEXT)


def _shape(lines: Iterable[str], syntax: _Syntax) -> list[str]:
    """Return the lines that are not blank, without the whitespace that means nothing."""
    trimmed = (line.rstrip() if syntax.indented else line.strip() for line in lines)
    return [line for line in trimmed if line]


def _without_comment(line: str, marker: re.Pattern[str] | None) -> str:
    """Return what stands before a line comment.

    A quote before the marker leaves the line whole: the marker may be part of a string.
    """
    found = marker.search(line) if marker else None
    code = line[: found.start()] if found else line
    return line if _QUOTE.search(code) else code


def _uncommented(text: str, syntax: _Syntax) -> Iterator[str]:
    """Yield every line of text with its comment, if any, taken out."""
    inside = False
    for line in text.splitlines():
        code = line
        if syntax.block and (inside or line.lstrip().startswith("/*")):
            _, end, code = line.partition("*/")
            inside = not end
        yield _without_comment(code, syntax.comment)


def code_lines(path: str, text: str) -> list[str]:
    """Return the lines of text that hold code: not blank and not comments alone."""
    syntax = _syntax(path)
    return _shape(_uncommented(text, syntax), syntax)


def _unspaced(lines: list[str]) -> str:
    """Return the text of lines without any whitespace."""
    return "".join("".join(lines).split())


def extent(path: str, before: str, after: str) -> Extent:
    """Tell what changed between two versions of the file at path."""
    syntax = _syntax(path)
    if _shape(before.splitlines(), syntax) == _shape(after.splitlines(), syntax):
        return Extent.LAYOUT
    old, new = code_lines(path, before), code_lines(path, after)
    if old == new:
        return Extent.COMMENTS
    return Extent.SPACING if _unspaced(old) == _unspaced(new) else Extent.WORK
