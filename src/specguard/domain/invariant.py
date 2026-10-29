"""Invariants: behavioural guarantees proven by deterministic commands."""

import shlex

from pydantic import Field, field_validator

from specguard.domain.base import FrozenModel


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

    Attributes:
        id: Short identifier shown in reports.
        description: Human-readable statement of the guarantee.
        command: Command line split by `split_command`; executed without a shell.
    """

    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    command: str = Field(min_length=1)

    @field_validator("command")
    @classmethod
    def _command_is_parsable(cls, value: str) -> str:
        """Reject commands that are blank or have unbalanced quotes."""
        if not split_command(value):
            msg = "invariant command must contain at least one token"
            raise ValueError(msg)
        return value

    @property
    def argv(self) -> tuple[str, ...]:
        """Return the command split into an argument vector, honouring quotes."""
        return tuple(split_command(self.command))
