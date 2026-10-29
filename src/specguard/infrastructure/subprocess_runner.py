"""Safe CommandRunnerPort implementation: no shell, captured output, hard timeouts."""

import logging
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

from specguard.domain.models import CommandResult

logger = logging.getLogger(__name__)

EXIT_TIMEOUT = 124
EXIT_NOT_FOUND = 127


def _as_text(stream: str | bytes | None) -> str:
    if isinstance(stream, bytes):
        return stream.decode("utf-8", errors="replace")
    return stream or ""


class SubprocessRunner:
    """Runs argv in cwd. Never raises for failing, missing or hanging commands."""

    def __init__(self, cwd: Path) -> None:
        self._cwd = cwd

    def run(self, argv: Sequence[str], timeout_s: float) -> CommandResult:
        if not argv:
            return CommandResult(exit_code=EXIT_NOT_FOUND, stderr="empty command")
        executable = shutil.which(argv[0]) or argv[0]
        logger.debug("Running %s (timeout %.1fs)", list(argv), timeout_s)
        try:
            proc = subprocess.run(
                [executable, *argv[1:]],
                cwd=self._cwd,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            logger.warning("Command timed out after %.1fs: %s", timeout_s, list(argv))
            out, err = _as_text(exc.stdout), _as_text(exc.stderr)
            return CommandResult(exit_code=EXIT_TIMEOUT, stdout=out, stderr=err, timed_out=True)
        except OSError as exc:
            logger.warning("Command could not start: %s (%s)", argv[0], exc)
            reason = f"cannot execute {argv[0]}: {exc}"
            return CommandResult(exit_code=EXIT_NOT_FOUND, stderr=reason)
        return CommandResult(exit_code=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)
