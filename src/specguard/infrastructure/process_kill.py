"""Kill processes, parents first: a known set, and the marked strays of a finished command.

The order matters because a shell that waits for a child runs its next command as soon as
that child dies. Killed before its parent, a child sets off a process that no reading of
the process table has seen yet.

The strays are looked for more than once. One look at the process table can miss a
process that was being created, or whose marked parent exited, while the look was under
way. So there are at least MIN_LOOKS looks, and another one for as long as a look finds a
marked process or cannot read a process that appeared since the look before: it may have
been marked and have started the next one. A process whose environment was read once is
not read again.

The sweep is bounded: after MAX_LOOKS looks it stops, with a warning if it found a marked
process. A program that keeps starting its own successor can therefore outlive the
command. Without one the machine is just busy: other users' processes cannot be read, and
on macOS new ones appear all the time.
"""

import contextlib
import logging
from collections.abc import Callable, Iterable, Iterator

import psutil

from specguard.infrastructure.run_marker import RUN_ID_VAR, environment

logger = logging.getLogger(__name__)

MIN_LOOKS = 2
MAX_LOOKS = 8
GAVE_UP = (
    "Processes kept appearing through %d looks after a command, marked or gone before they "
    "could be read; what it started may still run, with SPECGUARD_RUN_ID=%s in its environment"
)


def birth_order(process: psutil.Process) -> tuple[float, int]:
    """Return a sort key that puts a parent before the processes it started.

    A parent is older than its child. Start times are coarse (10 ms on Linux), so equal
    ones are settled by pid, which grows until it wraps. A start time that cannot be
    read counts as the oldest.
    """
    try:
        return (process.create_time(), process.pid)
    except psutil.Error:
        return (0.0, process.pid)


def kill_all(processes: Iterable[psutil.Process]) -> None:
    """Kill each process, oldest first; ones that exited or whose pid was reused are skipped."""
    for process in sorted(processes, key=birth_order):
        # psutil checks the process identity, so a recycled pid is never killed by mistake.
        with contextlib.suppress(psutil.Error):
            process.kill()


def _handles(
    pids: Iterable[int], open_process: Callable[[int], psutil.Process]
) -> Iterator[psutil.Process]:
    """Yield a new handle on each process of pids that still exists when its turn comes."""
    # New every time: a kept handle can outlive its process, and psutil refuses to kill
    # the next process that gets the same pid through it.
    for pid in pids:
        with contextlib.suppress(psutil.Error):
            yield open_process(pid)


def _look(
    run_id: str, processes: Iterable[psutil.Process], cleared: set[psutil.Process]
) -> tuple[list[psutil.Process], set[int]]:
    """Read the environment of each process that is not in cleared; add it if it has one.

    Returns:
        The processes that carry run_id, and the pids of those that are in cleared now.
    """
    marked: list[psutil.Process] = []
    read: set[int] = set()
    for process in processes:
        if process not in cleared:
            env = environment(process)
            if env.get(RUN_ID_VAR) == run_id:
                logger.debug("Pid %d was left behind by run %s", process.pid, run_id)
                marked.append(process)
            if env:
                cleared.add(process)
        if process in cleared:
            read.add(process.pid)
    return marked, read


def kill_marked(
    run_id: str,
    list_pids: Callable[[], list[int]] = psutil.pids,
    open_process: Callable[[int], psutil.Process] = psutil.Process,
) -> None:
    """Kill every process whose start-up environment carries run_id.

    Args:
        run_id: The marker to look for.
        list_pids: Returns the pid of every process.
        open_process: Returns a handle on the process with a pid; psutil.Error if it is gone.
    """
    cleared, found = set[psutil.Process](), False
    known: frozenset[int] = frozenset()
    for look in range(1, MAX_LOOKS + 1):
        # New ones first: opening every process takes longer than a short-lived one lasts.
        pids = sorted(list_pids(), key=known.__contains__)
        marked, read = _look(run_id, _handles(pids, open_process), cleared)
        kill_all(marked)
        found |= bool(marked)
        unread_newcomers = frozenset(pids) - known - read
        known = frozenset(pids)
        if look >= MIN_LOOKS and not marked and not unread_newcomers:
            return
    logger.log(logging.WARNING if found else logging.DEBUG, GAVE_UP, MAX_LOOKS, run_id)
