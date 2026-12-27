"""The run marker: how the processes a command started are recognised after it is over.

Every command carries a unique run id in its environment, which the processes it starts
inherit, so they can be found wherever they sit in the process table: detached,
re-parented or in another session. A process started with a cleaned environment does not
carry the marker.
"""

import contextlib
import secrets
from collections.abc import Iterator, Mapping

import psutil

RUN_ID_VAR = "SPECGUARD_RUN_ID"


def new_run_id() -> str:
    """Return a random id that no other command run shares."""
    return secrets.token_hex(16)


def marked_environment(base: Mapping[str, str], run_id: str) -> Mapping[str, str]:
    """Return a copy of base that carries run_id, for the command about to start."""
    return {**base, RUN_ID_VAR: run_id}


def marker_of(process: psutil.Process) -> str | None:
    """Return the run id in the environment process started with, or None.

    None also answers for a process that is gone or that the OS does not let us inspect.
    """
    try:
        return process.environ().get(RUN_ID_VAR)
    except (psutil.Error, OSError):
        return None


def _processes() -> Iterator[psutil.Process]:
    """Yield a new handle on every process that still exists when its turn comes."""
    # Not psutil.process_iter: its cache can return the handle of an earlier process
    # that had the same pid, and psutil refuses to kill through a stale handle.
    for pid in psutil.pids():
        with contextlib.suppress(psutil.Error):
            yield psutil.Process(pid)


def marked(run_id: str) -> tuple[psutil.Process, ...]:
    """Return every process whose start-up environment carries run_id."""
    return tuple(process for process in _processes() if marker_of(process) == run_id)
