"""Process-tree reaping with real child and grandchild processes."""

import subprocess
import sys
import time
from pathlib import Path

import psutil

from specguard.infrastructure.process_tree import descendants, kill_all, wait_and_reap
from specguard.infrastructure.subprocess_runner import SubprocessRunner

# Parent starts a long-sleeping grandchild that inherits its stdout, records the
# grandchild's pid, then (optionally) sleeps itself.
SPAWN = (
    "import subprocess, sys, time; "
    "g = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
    "open(sys.argv[1], 'w').write(str(g.pid)); print('parent done', flush=True); "
    "time.sleep(float(sys.argv[2]))"
)


def _alive(pid: int) -> bool:
    """Return True if pid runs and is not a zombie waiting to be reaped."""
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def _eventually_dead(pid: int) -> bool:
    """Poll for up to 5 s until pid is gone (kill delivery is asynchronous)."""
    deadline = time.monotonic() + 5
    while _alive(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    return not _alive(pid)


def test_grandchild_holding_stdout_cannot_fake_a_timeout(tmp_path: Path) -> None:
    """The parent's real exit code comes back at once and the stray grandchild is killed."""
    pid_file = tmp_path / "grandchild.pid"
    started = time.monotonic()
    # The parent lingers 1 s so its grandchild is seen even on slow (Windows) start-up.
    argv = [sys.executable, "-c", SPAWN, str(pid_file), "1"]
    result = SubprocessRunner(tmp_path).run(argv, timeout_s=20)
    assert (result.exit_code, result.timed_out, result.stdout) == (0, False, "parent done\n")
    assert time.monotonic() - started < 10
    assert _eventually_dead(int(pid_file.read_text()))


def test_timeout_kills_the_whole_tree(tmp_path: Path) -> None:
    """On timeout both the command and its grandchild are killed."""
    pid_file = tmp_path / "grandchild.pid"
    argv = [sys.executable, "-c", SPAWN, str(pid_file), "60"]
    # Generous enough for two interpreters to start on slow CI runners, far below 60 s.
    result = SubprocessRunner(tmp_path).run(argv, timeout_s=8)
    assert (result.timed_out, result.exit_code) == (True, 124)
    assert "parent done" in result.stdout
    assert _eventually_dead(int(pid_file.read_text()))


def test_helpers_tolerate_processes_that_already_exited() -> None:
    """Scanning or killing a finished process is a no-op, never an error."""
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    gone = psutil.Process(proc.pid)
    proc.wait()
    assert descendants(proc.pid) == ()
    kill_all([gone])
    assert wait_and_reap(subprocess.Popen([sys.executable, "-c", "pass"]), 10) is False
