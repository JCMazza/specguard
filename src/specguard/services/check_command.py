"""The check command of a new spec: the one its author names, else the one its files call for.

`init` writes this command into the starter invariant. A test command for another
toolchain cannot run, so none is guessed: when the files call for no known command, or
for several, the author is asked to name one.
"""

import posixpath
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.system_ports import RepoScannerPort
from specguard.services.triage import COMMANDS, UNKNOWN_LANGUAGE

NAME_ONE = "Name the command that proves this spec with --check-cmd."
NONE_KNOWN = (
    "No test command is known for the files the spec touches or for any other file in "
    f"the project. {NAME_ONE}"
)


@dataclass(frozen=True)
class CheckCommand:
    """The command of a new spec's starter invariant.

    Attributes:
        command: The command line, not yet validated.
        reason: Why this command, as a clause that names the deciding file; None when
            the author named the command.
    """

    command: str
    reason: str | None = None


@dataclass(frozen=True)
class _Suite:
    """A test command and the first file whose language calls for it."""

    command: str
    path: str


def _suites(paths: Iterable[str]) -> tuple[_Suite, ...]:
    """Return each test command the paths' languages call for, in order of first appearance."""
    first: dict[str, str] = {}
    for path in paths:
        suffix = posixpath.splitext(path.strip())[1].lower()
        command = COMMANDS.get(suffix, UNKNOWN_LANGUAGE).suite
        if command != UNKNOWN_LANGUAGE.suite:
            first.setdefault(command, path)
    return tuple(_Suite(command, path) for command, path in first.items())


def _refusal(found: Sequence[_Suite], owner: str) -> SpecValidationError:
    """Word why no command was chosen among found, the commands for the files that owner has."""
    if not found:
        return SpecValidationError(NONE_KNOWN)
    listed = ", ".join(f"`{suite.command}` ({suite.path})" for suite in found)
    return SpecValidationError(
        f"No single test command fits the files {owner}: {listed}. {NAME_ONE}"
    )


def choose_check_command(
    scanner: RepoScannerPort, given: str | None, touches: Sequence[str]
) -> CheckCommand:
    """Return the command the author gave, or the test command the spec's files call for.

    The touched files decide. When none of them is in a language with a known test
    command, the project's files do.

    Args:
        scanner: Lists the project's files; asked only when the touched files decide nothing.
        given: The author's command, or None when the author named none.
        touches: The files the spec declares, as the author typed them.

    Raises:
        SpecValidationError: No command was given and the files call for none, or for
            more than one.
    """
    if given is not None:
        return CheckCommand(given)
    declared = _suites(touches)
    owner = "the spec touches" if declared else "the project has"
    found = declared or _suites(scanner.list_files())
    if len(found) != 1:
        raise _refusal(found, owner)
    return CheckCommand(found[0].command, f"{owner} {found[0].path}")
