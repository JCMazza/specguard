"""The streams the CLI prints to, set up so that what is piped is as whole as what is shown."""

import io
import os
import sys
from collections.abc import Mapping
from typing import TextIO

from rich.console import Console

# Columns for output that no terminal wraps: enough to keep a deep path on one line.
PIPED_WIDTH = 200


def tolerate_unencodable(stream: TextIO) -> None:
    """Have stream write a character its encoding lacks as a backslash escape, not raise.

    Up to Python 3.14 a redirected stdout on Windows uses the ANSI code page and refuses
    what that page lacks, so one arrow in a finding would end the command in a traceback.
    Only a stream that encodes to a file can be reconfigured; any other has no encoding
    to fail. stderr needs no such call: Python opens it tolerant.
    """
    if isinstance(stream, io.TextIOWrapper):
        stream.reconfigure(errors="backslashreplace")


def terminal_in_reach(platform: str, *, stdin: bool, stdout: bool, stderr: bool) -> bool:
    """Return True when Rich can measure a terminal, whether or not stdout is one.

    Rich asks the standard streams in turn for a terminal's size, so a report piped to
    `less` or `tee` at a terminal is laid out to that terminal. On Windows it asks only
    the two output streams.

    Args:
        platform: The machine's sys.platform.
        stdin: Whether standard input is a terminal.
        stdout: Whether standard output is a terminal.
        stderr: Whether standard error is a terminal.
    """
    return stdout or stderr or (stdin and platform != "win32")


def output_width(in_reach: bool, env: Mapping[str, str]) -> int | None:
    """Return the width for the console on stdout, or None to let Rich measure it.

    Rich measures a terminal on a standard stream and obeys a numeric COLUMNS. Given
    neither it assumes 80 columns, which folds the paths of a report read in a CI log
    or by an agent.

    Args:
        in_reach: Whether Rich has a terminal to measure, as terminal_in_reach tells.
        env: The process environment.
    """
    if in_reach or env.get("COLUMNS", "").isdigit():
        return None
    return PIPED_WIDTH


def shown_on_terminal(stream: TextIO | None) -> bool:
    """Return True when stream is an open terminal, one whose width Rich can measure.

    Unlike standard input, where a person must be able to type, output only has to be
    displayed, so isatty() settles it on every OS. A process started without the stream
    has None there, and a closed stream raises when asked; neither has a width.
    """
    try:
        return stream is not None and stream.isatty()
    except ValueError:
        return False


def stdout_console() -> Console:
    """Return the console for a command's results."""
    stdin, stdout, stderr = (shown_on_terminal(s) for s in (sys.stdin, sys.stdout, sys.stderr))
    in_reach = terminal_in_reach(sys.platform, stdin=stdin, stdout=stdout, stderr=stderr)
    return Console(width=output_width(in_reach, os.environ))


def stderr_console() -> Console:
    """Return the console for error lines and log records."""
    return Console(stderr=True)
