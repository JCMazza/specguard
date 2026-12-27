"""Invariants: behavioural guarantees proven by deterministic commands."""

import shlex

from pydantic import Field, field_validator

from specguard.domain.base import FrozenModel
from specguard.domain.shell_syntax import find_shell_syntax

_NO_SHELL = (
    'commands run without a shell; use `sh -c "..."` or `env NAME=value ...`'
    " (quote the word to pass it literally)"
)
# A YAML block scalar written `|` or `>` ends in a line break that the page does not show.
_ONE_LINE = (
    "must be a single line with no trailing line break"
    " (in YAML use a plain or quoted value, or a block scalar with |- or >-)"
)


def split_command(command: str) -> list[str]:
    r"""Split a command line like a POSIX shell, except that backslashes are literal.

    Quotes group words on every platform, and Windows paths such as
    `scripts\check.py` survive intact (POSIX shlex would eat the backslashes).

    Raises:
        ValueError: Quotes are unbalanced.
    """
    lexer = shlex.shlex(command, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    lexer.escape = ""
    return list(lexer)


class Invariant(FrozenModel):
    """A behavioural guarantee proven by running a deterministic command.

    The fields are strict strings: a human approves the text of a spec, so nothing else
    (bytes, for one) is converted into it.

    Attributes:
        id: Short single-line identifier shown in reports.
        description: Human-readable statement of the guarantee.
        command: One single-line command, split by `split_command` and executed without a
            shell. Operators, redirections and a leading `NAME=value` are rejected unless quoted.
    """

    id: str = Field(min_length=1, strict=True)
    description: str = Field(min_length=1, strict=True)
    command: str = Field(min_length=1, strict=True)

    @field_validator("id", "command")
    @classmethod
    def _is_single_line(cls, value: str) -> str:
        """Reject line breaks, which let one value pose as several lines of the contract."""
        if value.splitlines() != [value]:
            raise ValueError(_ONE_LINE)
        return value

    @field_validator("command")
    @classmethod
    def _command_is_runnable(cls, value: str) -> str:
        """Reject commands that are blank, have unbalanced quotes or need a shell."""
        if not split_command(value):
            msg = "invariant command must contain at least one token"
            raise ValueError(msg)
        word = find_shell_syntax(value)
        if word is not None:
            msg = f"{word!r} is shell syntax: {_NO_SHELL}"
            raise ValueError(msg)
        return value

    @property
    def argv(self) -> tuple[str, ...]:
        """Return the command split into an argument vector, honouring quotes."""
        return tuple(split_command(self.command))
