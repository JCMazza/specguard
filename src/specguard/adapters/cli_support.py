"""CLI plumbing kept out of cli.py: shared options, service lookup and the error boundary."""

import functools
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from specguard.adapters import formatters
from specguard.adapters.wiring import Services, build_services
from specguard.domain.exceptions import SpecGuardError

EXIT_FAILED = 1
EXIT_ERROR = 2

RootOpt = Annotated[
    Path, typer.Option("--root", "-C", help="Project root.", exists=True, file_okay=False)
]
VerboseOpt = Annotated[bool, typer.Option("--verbose", "-v", help="Debug logging to stderr.")]


@dataclass(frozen=True)
class CliOptions:
    """Global options parsed by the top-level callback and stored on the Typer context.

    Attributes:
        root: Project root directory.
    """

    root: Path = Path()


def services_for(ctx: typer.Context) -> Services:
    """Build the wired services for the project root chosen on the command line."""
    return build_services(ctx.ensure_object(CliOptions).root)


def guarded[**P](command: Callable[P, None]) -> Callable[P, None]:
    """Wrap a command so expected SpecGuardErrors print one line and exit with code 2.

    This is the CLI's single error boundary; unexpected exceptions still surface as
    tracebacks because they indicate bugs. functools.wraps keeps the signature that
    Typer introspects to build options.
    """

    @functools.wraps(command)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> None:
        """Invoke the command, translating domain errors into a clean exit."""
        try:
            command(*args, **kwargs)
        except SpecGuardError as exc:
            formatters.render_error(Console(stderr=True), exc)
            raise typer.Exit(EXIT_ERROR) from exc

    return wrapper
