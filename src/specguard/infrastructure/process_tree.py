"""Wait for a child process while tracking its descendants, then reap the whole tree."""

import contextlib
import logging
import subprocess
import time
from collections.abc import Iterable

import psutil

logger = logging.getLogger(__name__)

# How often descendants are re-scanned while waiting; also bounds kill latency.
POLL_S = 0.05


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


def wait_and_reap(proc: subprocess.Popen[bytes], timeout_s: float) -> bool:
    """Wait for proc, then kill every descendant it left behind.

    Descendants are recorded while proc runs, because once it exits orphans are
    re-parented and can no longer be found from its pid.

    Returns:
        True if proc had to be killed for exceeding timeout_s.
    """
    deadline = time.monotonic() + timeout_s
    seen: dict[int, psutil.Process] = {}
    while True:
        seen |= {child.pid: child for child in descendants(proc.pid)}
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            proc.kill()
            proc.wait()
            kill_all(seen.values())
            return True
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=min(POLL_S, remaining))
            kill_all(seen.values())
            return False
