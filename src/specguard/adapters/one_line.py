"""One-line display of values that come from spec files, which an agent may have written.

A reviewer approves what the terminal shows, so a value must not be able to hide
characters, move the cursor or start a line that looks like part of the panel.
"""

import re
from collections.abc import Sequence

# split_command separates words at whitespace and groups them with either kind of quote.
_NEEDS_QUOTES = re.compile(r"""[\s'"]""")


def exact(text: str) -> str:
    """Return text unchanged, except that each invisible character is spelled out.

    Line breaks, tabs, terminal escapes, bidi controls and non-ASCII spaces become
    `<U+XXXX>`, so paths and commands are shown character for character on one line.
    """
    return "".join(char if char.isprintable() else f"<U+{ord(char):04X}>" for char in text)


def prose(text: str) -> str:
    """Return descriptive text on one line: whitespace runs collapse to a single space."""
    return exact(" ".join(text.split()))


def prose_lines(text: str) -> list[str]:
    """Return descriptive text line by line, each as prose(); blank lines are left out."""
    return [prose(line) for line in text.splitlines() if line.strip()]


def _word(argument: str) -> str:
    """Quote one argument only if it needs it, so split_command reads the same word back.

    The command dialect has no escape character: a backslash is an ordinary character
    and is never doubled, and a quote can only be written inside the other kind.
    """
    if argument and not _NEEDS_QUOTES.search(argument):
        return argument
    if "'" not in argument:
        return f"'{argument}'"
    return '"' + argument.replace('"', '"\'"\'"') + '"'


def command_line(argv: Sequence[str]) -> str:
    """Return argv as the command line that split_command parses into exactly argv."""
    return " ".join(_word(argument) for argument in argv)
