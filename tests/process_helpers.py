"""Helpers for tests that start real processes: a scripted launcher and liveness polling."""

import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from pathlib import Path

import psutil

from specguard.infrastructure.run_marker import RUN_ID_VAR, environment, marked_environment

# Slow CI runners take seconds to start an interpreter or to deliver a kill. A passing
# test never waits this long; only a failing one does.
DEADLINE_S = 30.0

# Starts a child that sleeps for a minute in its own session and inherits stdout, writes
# the child's pid to argv[1], prints a line and lingers for argv[2] seconds. The child's
# environment is the launcher's without the variable named by argv[3].
LAUNCHER = (
    "import os, subprocess, sys, time; "
    "env = {k: v for k, v in os.environ.items() if k != sys.argv[3]}; "
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], "
    "env=env, start_new_session=True); "
    "open(sys.argv[1], 'w').write(str(child.pid)); print('launcher done', flush=True); "
    "time.sleep(float(sys.argv[2]))"
)
# For argv[3]: no variable has this name, so the child inherits the whole environment.
KEEP_ENVIRONMENT = "-"
SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]


def eventually(condition: Callable[[], bool]) -> bool:
    """Poll condition until it holds or DEADLINE_S passes; return whether it held."""
    deadline = time.monotonic() + DEADLINE_S
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.05)
    return condition()


def alive(pid: int) -> bool:
    """Return True if pid runs and is not a zombie waiting to be reaped."""
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def eventually_dead(pid: int) -> bool:
    """Wait for pid to be gone; kill delivery is asynchronous."""
    return eventually(lambda: not alive(pid))


def read_pid(pid_file: Path) -> int:
    """Return the pid the launcher wrote, waiting for a launcher that is still starting."""
    assert eventually(lambda: pid_file.is_file() and pid_file.read_text().isdigit())
    return int(pid_file.read_text())


def marked_pids(run_id: str) -> set[int]:
    """Return the pids of the processes whose environment carries run_id."""
    return {p.pid for p in psutil.process_iter() if environment(p).get(RUN_ID_VAR) == run_id}


def sleepers(run_id: str, count: int) -> list[subprocess.Popen[bytes]]:
    """Start count processes marked run_id and wait until their environments can be read."""
    env = marked_environment(os.environ, run_id)
    procs = [subprocess.Popen(SLEEP, env=env) for _ in range(count)]
    assert eventually(lambda: {proc.pid for proc in procs} <= marked_pids(run_id))
    return procs


class ScriptedTable:
    """A process table that reads as scripted: one listing for each look of a sweep.

    A listing holds handles, and bare pids for processes that are gone before they can
    be opened.
    """

    def __init__(self, *listings: Iterable[psutil.Process | int]) -> None:
        """Script the listings, in the order in which the looks get them."""
        self._listings = [list(listing) for listing in listings]
        self._handles: dict[int, psutil.Process] = {}

    @property
    def unused(self) -> int:
        """Return how many listings no look has asked for."""
        return len(self._listings)

    def pids(self) -> list[int]:
        """Start the next look: return the pids of its listing, in the scripted order."""
        listing = self._listings.pop(0)
        self._handles = {entry.pid: entry for entry in listing if not isinstance(entry, int)}
        return [entry if isinstance(entry, int) else entry.pid for entry in listing]

    def open(self, pid: int) -> psutil.Process:
        """Return the handle scripted for pid, or raise as psutil does when pid is gone."""
        if pid not in self._handles:
            raise psutil.NoSuchProcess(pid)
        return self._handles[pid]
