"""Safe CommandRunnerPort implementation: no shell, no stdin, bounded output, full cleanup.

Output is bounded for commands whose output people read; git plumbing, whose output is
parsed, runs without the cap.
"""

import io
import logging
import os
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import IO

from specguard.domain.results import CommandResult
from specguard.infrastructure.executables import resolve_program
from specguard.infrastructure.process_tree import wait_and_reap
from specguard.infrastructure.run_marker import marked_environment, new_run_id

logger = logging.getLogger(__name__)

EXIT_TIMEOUT = 124
EXIT_NOT_FOUND = 127
MAX_OUTPUT_BYTES = 1_000_000


def read_tail(stream: IO[bytes], limit: int) -> str:
    """Decode at most the last `limit` bytes of a captured stream, noting any truncation.

    Line endings are normalised to LF, as text-mode pipes did, so output reads the same
    on Windows (CRLF) as elsewhere.
    """
    size = stream.seek(0, io.SEEK_END)
    start = max(0, size - limit)
    stream.seek(start)
    text = stream.read().decode("utf-8", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return f"[... {start} earlier bytes truncated ...]\n{text}" if start else text


def read_all(stream: IO[bytes]) -> str:
    """Decode a whole captured stream as written, for output that is parsed, not shown."""
    stream.seek(0)
    return stream.read().decode("utf-8", errors="replace")


class SubprocessRunner:
    """Runs argv in cwd. Never raises for failing, missing or hanging commands."""

    def __init__(
        self,
        cwd: Path,
        max_output_bytes: int | None = MAX_OUTPUT_BYTES,
        env: Mapping[str, str] | None = None,
        run_id_source: Callable[[], str] = new_run_id,
    ) -> None:
        """Create a runner.

        Args:
            cwd: Working directory for every command.
            max_output_bytes: Bytes kept from the end of stdout and of stderr. None keeps
                both streams whole and unaltered, which output that is parsed requires.
            env: Environment for every command. None inherits this process's own.
            run_id_source: Returns the id that marks one command's processes for
                cleanup; it must differ for every call.
        """
        self._cwd = cwd
        self._max_output_bytes = max_output_bytes
        self._env = env
        self._run_id_source = run_id_source

    def run(self, argv: Sequence[str], timeout_s: float) -> CommandResult:
        """Execute argv and capture its result (see CommandRunnerPort)."""
        if not argv:
            return CommandResult(exit_code=EXIT_NOT_FOUND, stderr="empty command")
        executable = resolve_program(argv[0])
        if executable is None:
            # Never fall back to the bare name: Windows would then search the cwd itself.
            reason = f"command not found on PATH: {argv[0]}"
            return CommandResult(exit_code=EXIT_NOT_FOUND, stderr=reason)
        logger.debug("Running %s (timeout %.1fs)", list(argv), timeout_s)
        return self._execute([executable, *argv[1:]], argv[0], timeout_s)

    def _execute(self, argv: list[str], label: str, timeout_s: float) -> CommandResult:
        """Run argv with output in temp files, which grandchildren cannot hold hostage."""
        run_id = self._run_id_source()
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            try:
                proc = self._start(argv, run_id, out, err)
            except OSError as exc:
                logger.warning("Command could not start: %s (%s)", label, exc)
                return CommandResult(
                    exit_code=EXIT_NOT_FOUND, stderr=f"cannot execute {label}: {exc}"
                )
            timed_out = wait_and_reap(proc, timeout_s, run_id)
            if timed_out:
                logger.warning("Command timed out after %.1fs: %s", timeout_s, argv)
            return CommandResult(
                exit_code=EXIT_TIMEOUT if timed_out else proc.returncode,
                stdout=self._decode(out),
                stderr=self._decode(err),
                timed_out=timed_out,
            )

    def _start(
        self, argv: list[str], run_id: str, out: IO[bytes], err: IO[bytes]
    ) -> subprocess.Popen[bytes]:
        """Start argv with no shell and no stdin, marked with run_id for the cleanup."""
        env = marked_environment(os.environ if self._env is None else self._env, run_id)
        # Under specguard-mcp our own stdin is the JSON-RPC stream; a child must not read it.
        return subprocess.Popen(
            argv, cwd=self._cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err
        )

    def _decode(self, stream: IO[bytes]) -> str:
        """Decode a captured stream: all of it without a cap, otherwise its tail."""
        if self._max_output_bytes is None:
            return read_all(stream)
        return read_tail(stream, self._max_output_bytes)
