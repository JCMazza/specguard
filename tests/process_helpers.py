"""Helpers for tests that start real processes: a scripted launcher and liveness polling."""

import time
from collections.abc import Callable
from pathlib import Path

import psutil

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
