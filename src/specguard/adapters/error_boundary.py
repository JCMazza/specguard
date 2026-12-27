"""The CLI's single error boundary: a failure the user can fix is one line and exit code 2."""

import functools
import logging
from collections.abc import Callable

import typer

from specguard.adapters import formatters
from specguard.adapters.cli_support import EXIT_ERROR
from specguard.adapters.consoles import stderr_console
from specguard.domain.exceptions import SpecGuardError

logger = logging.getLogger(__name__)

WHERE = "`specguard -v <command>` shows where it happened."


def _refused_by_the_machine(exc: Exception) -> SpecGuardError:
    """Word a filesystem or codec failure as one line, keeping its traceback for -v."""
    logger.debug("The command stopped at a file it could not use", exc_info=exc)
    detail = " ".join(str(exc).split())
    return SpecGuardError(f"{detail} ({type(exc).__name__}). {WHERE}")


def guarded[**P](command: Callable[P, None]) -> Callable[P, None]:
    """Wrap a command so every failure the user can fix prints one line and exits with code 2.

    Such failures are specguard's own refusals and what the machine refuses: a file that
    cannot be read, written or decoded. Exit code 1 is thereby left to mean a failed
    verification. Any other exception is a bug and keeps its traceback. functools.wraps
    keeps the signature Typer reads to build options.
    """

    @functools.wraps(command)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> None:
        """Invoke the command, translating expected failures into a clean exit."""
        try:
            command(*args, **kwargs)
        except BrokenPipeError:
            # The reader of a pipe has gone; Typer ends such a run without a message.
            raise
        except (SpecGuardError, OSError, UnicodeError) as exc:
            known = exc if isinstance(exc, SpecGuardError) else _refused_by_the_machine(exc)
            formatters.render_error(stderr_console(), known)
            raise typer.Exit(EXIT_ERROR) from exc

    return wrapper
