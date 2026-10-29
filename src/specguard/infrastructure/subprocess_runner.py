"""Safe CommandRunnerPort implementation: no shell, captured output, hard timeouts."""

import logging
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

from specguard.domain.results import CommandResult

logger = logging.getLogger(__name__)

EXIT_TIMEOUT = 124
EXIT_NOT_FOUND = 127


def _as_text(stream: str | bytes | None) -> str:
    """Normalise captured output; TimeoutExpired may carry bytes even in text mode."""
    if isinstance(stream, bytes):
        return stream.decode("utf-8", errors="replace")
    return stream or ""


class SubprocessRunner:
    """Runs argv in cwd. Never raises for failing, missing or hanging commands."""

    def __init__(self, cwd: Path) -> None:
        """Create a runner.

        Args:
            cwd: Working directory for every command.
        """
        self._cwd = cwd

    def run(self, argv: Sequence[str], timeout_s: float) -> CommandResult:
        """Execute argv and capture its result (see CommandRunnerPort)."""
        if not argv:
            return CommandResult(exit_code=EXIT_NOT_FOUND, stderr="empty command")
        logger.debug("Running %s (timeout %.1fs)", list(argv), timeout_s)
        try:
            return self._spawn(argv, timeout_s)
        except subprocess.TimeoutExpired as exc:
            logger.warning("Command timed out after %.1fs: %s", timeout_s, list(argv))
            out, err = _as_text(exc.stdout), _as_text(exc.stderr)
            return CommandResult(exit_code=EXIT_TIMEOUT, stdout=out, stderr=err, timed_out=True)
        except OSError as exc:
            logger.warning("Command could not start: %s (%s)", argv[0], exc)
            reason = f"cannot execute {argv[0]}: {exc}"
            return CommandResult(exit_code=EXIT_NOT_FOUND, stderr=reason)

    def _spawn(self, argv: Sequence[str], timeout_s: float) -> CommandResult:
        """Start the process and wait for it; timeouts and OS errors propagate to run()."""
        # Resolve via PATH ourselves: on Windows this also finds .cmd/.bat shims.
        executable = shutil.which(argv[0]) or argv[0]
        # No shell: arguments are passed verbatim, so metacharacters are inert.
        proc = subprocess.run(
            [executable, *argv[1:]],
            cwd=self._cwd,
            capture_output=True,
            # Decode as UTF-8 explicitly: text=True would use the locale codec (cp1252
            # on Windows) and garble git's UTF-8 paths; bad bytes become U+FFFD.
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            check=False,
        )
        return CommandResult(exit_code=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)
