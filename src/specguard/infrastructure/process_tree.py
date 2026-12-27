"""Wait for a command, then kill what it started: its process tree and its marked strays.

Descendants are recorded while the command runs. When it is over they are killed, and so
is every process that carries the command's run marker (see run_marker), which finds the
ones no scan saw. A process that was started without the marker and outlived its parent
before a scan saw it is not found.
"""

import contextlib
import logging
import subprocess
import time
from collections.abc import Iterable

import psutil

from specguard.infrastructure.run_marker import marked

logger = logging.getLogger(__name__)

# A descendant scan reads the whole process table, so scans start sparse and get sparser.
FIRST_POLL_S = 0.05
MAX_POLL_S = 1.0


def descendants(pid: int) -> tuple[psutil.Process, ...]:
    """Return the live descendants of pid; empty if pid is gone or not visible to us."""
    try:
        return tuple(psutil.Process(pid).children(recursive=True))
    except psutil.Error:
        return ()


def kill_all(processes: Iterable[psutil.Process]) -> None:
    """Kill each process; ones that already exited (or whose pid was reused) are skipped."""
    for process in processes:
        # psutil checks the process identity, so a recycled pid is never killed by mistake.
        with contextlib.suppress(psutil.Error):
            process.kill()


def next_interval(interval: float) -> float:
    """Return the wait before the next descendant scan: twice as long, at most MAX_POLL_S."""
    return min(2 * interval, MAX_POLL_S)


def _wait(proc: subprocess.Popen[bytes], timeout_s: float, seen: set[psutil.Process]) -> bool:
    """Wait for proc to exit, adding its descendants to seen; True if timeout_s ran out.

    Descendants are recorded while proc runs, because once it exits orphans are
    re-parented and can no longer be found from its pid.
    """
    deadline = time.monotonic() + timeout_s
    interval = FIRST_POLL_S
    while (remaining := deadline - time.monotonic()) > 0:
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=min(interval, remaining))
            return False
        seen.update(descendants(proc.pid))
        interval = next_interval(interval)
    return True


def _reap(proc: subprocess.Popen[bytes], seen: Iterable[psutil.Process], run_id: str) -> None:
    """Kill proc if it still runs, the descendants seen, and every process marked run_id."""
    proc.kill()
    proc.wait()
    kill_all(seen)
    strays = marked(run_id)
    kill_all(strays)
    if strays:
        logger.debug("Killed %d process(es) left behind by run %s", len(strays), run_id)
        # A stray may have started another process after the table was listed.
        kill_all(marked(run_id))


def wait_and_reap(proc: subprocess.Popen[bytes], timeout_s: float, run_id: str) -> bool:
    """Wait for proc, then kill it and everything it started, however the wait ended.

    The cleanup also runs when the wait is interrupted (Ctrl+C) or fails; the
    interruption is raised again afterwards.

    Args:
        proc: The command, started with `marked_environment(..., run_id)`.
        timeout_s: Seconds after which the command is killed.
        run_id: The marker carried by the processes the command started.

    Returns:
        True if proc had to be killed for exceeding timeout_s.
    """
    seen: set[psutil.Process] = set()
    try:
        return _wait(proc, timeout_s, seen)
    finally:
        _reap(proc, seen, run_id)
