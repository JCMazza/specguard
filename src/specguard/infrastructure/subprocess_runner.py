"""Safe CommandRunnerPort implementation: no shell, no stdin, a capped result, full cleanup.

specguard starts no shell, so arguments reach the program as written. One exception is
Windows itself: it runs a `.bat` or `.cmd` program through cmd.exe, which reads the
arguments again. Output is captured in temporary files that grow with what the command
writes; the result keeps the last MAX_OUTPUT_BYTES of each stream for commands whose
output people read, and everything for git plumbing, whose output is parsed.
"""

import logging
import os
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import IO

from specguard.domain.results import CommandResult
from specguard.infrastructure.captured_output import read_all, read_tail
from specguard.infrastructure.executables import resolve_program
from specguard.infrastructure.process_tree import wait_and_reap
from specguard.infrastructure.run_marker import marked_environment, new_run_id
from specguard.infrastructure.termination import STARTING

logger = logging.getLogger(__name__)

EXIT_TIMEOUT = 124
EXIT_NOT_FOUND = 127
MAX_OUTPUT_BYTES = 1_000_000
# States where the program was sought and nothing else: the text is quoted for invariant
# commands and for git alike, so advice that fits one would mislead for the other.
NOT_FOUND = (
    "{}: command not found on the PATH of the specguard process, whose relative entries are skipped"
)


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
        # Absolute, because a relative program is joined to it before the command starts
        # there: a relative directory would then be applied twice.
        self._cwd = cwd.absolute()
        self._max_output_bytes = max_output_bytes
        self._env = env
        self._run_id_source = run_id_source

    def run(self, argv: Sequence[str], timeout_s: float) -> CommandResult:
        """Execute argv and capture its result (see CommandRunnerPort)."""
        if not argv:
            return CommandResult(exit_code=EXIT_NOT_FOUND, stderr="empty command")
        executable = resolve_program(argv[0], self._cwd, os.environ)
        if executable is None:
            # Never fall back to the bare name: Windows would then search the cwd itself.
            return CommandResult(exit_code=EXIT_NOT_FOUND, stderr=NOT_FOUND.format(argv[0]))
        logger.debug("Running %s as %s (timeout %.1fs)", list(argv), executable, timeout_s)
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
        with STARTING:
            return subprocess.Popen(
                argv, cwd=self._cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err
            )

    def _decode(self, stream: IO[bytes]) -> str:
        """Decode a captured stream: all of it without a cap, otherwise its tail."""
        if self._max_output_bytes is None:
            return read_all(stream)
        return read_tail(stream, self._max_output_bytes)
