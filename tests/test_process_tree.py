"""Process-tree reaping through the runner, with real launchers and the children they leave."""

import os
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest

from specguard.infrastructure.process_tree import (
    FIRST_POLL_S,
    MAX_POLL_S,
    descendants,
    kill_all,
    next_interval,
    wait_and_reap,
)
from specguard.infrastructure.run_marker import RUN_ID_VAR, marked_environment, new_run_id
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from tests.process_helpers import KEEP_ENVIRONMENT, LAUNCHER, eventually_dead, read_pid


def _launcher(pid_file: Path, linger_s: int, withheld: str) -> list[str]:
    """Build the argv of a launcher whose child lacks the environment variable withheld."""
    return [sys.executable, "-c", LAUNCHER, str(pid_file), str(linger_s), withheld]


def test_child_of_a_launcher_that_exits_at_once_is_killed(tmp_path: Path) -> None:
    """The launcher's exit code comes back at once; its detached child does not survive.

    No scan can see the child, because the launcher is gone before the first one, and
    the child holds the launcher's stdout open, which must not delay the result.
    """
    pid_file = tmp_path / "child.pid"
    started = time.monotonic()
    result = SubprocessRunner(tmp_path).run(_launcher(pid_file, 0, KEEP_ENVIRONMENT), 60)
    assert (result.exit_code, result.timed_out, result.stdout) == (0, False, "launcher done\n")
    assert time.monotonic() - started < 30
    assert eventually_dead(read_pid(pid_file))


def test_timeout_kills_the_whole_tree(tmp_path: Path) -> None:
    """On timeout the command and its child are killed and the partial output is kept."""
    pid_file = tmp_path / "child.pid"
    # Generous enough for two interpreters to start on slow CI runners, far below 60 s.
    result = SubprocessRunner(tmp_path).run(_launcher(pid_file, 60, KEEP_ENVIRONMENT), 8)
    assert (result.timed_out, result.exit_code) == (True, 124)
    assert "launcher done" in result.stdout
    assert eventually_dead(read_pid(pid_file))


def test_descendant_without_the_marker_is_killed_once_a_scan_saw_it(tmp_path: Path) -> None:
    """A child started without the run id is recorded as a descendant and killed on timeout."""
    run_id, pid_file = new_run_id(), tmp_path / "child.pid"
    env = marked_environment(os.environ, run_id)
    proc = subprocess.Popen(_launcher(pid_file, 60, RUN_ID_VAR), env=env)
    # The child exists before the wait starts, so the scan that precedes the kill sees it.
    child = read_pid(pid_file)
    assert wait_and_reap(proc, 0.3, run_id) is True
    assert proc.returncode not in {None, 0}
    assert eventually_dead(child)


@pytest.mark.parametrize(
    ("interval", "following"),
    [(FIRST_POLL_S, 0.1), (0.4, 0.8), (0.8, MAX_POLL_S), (MAX_POLL_S, MAX_POLL_S)],
)
def test_scans_back_off_to_once_a_second(interval: float, following: float) -> None:
    """The wait between descendant scans doubles from 50 ms and never exceeds one second."""
    assert next_interval(interval) == following
    assert (FIRST_POLL_S, MAX_POLL_S) == (0.05, 1.0)


def test_helpers_tolerate_processes_that_already_exited() -> None:
    """Scanning, killing or reaping a finished process is a no-op, never an error."""
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    gone = psutil.Process(proc.pid)
    proc.wait()
    assert descendants(proc.pid) == ()
    kill_all([gone])
    finished = subprocess.Popen([sys.executable, "-c", "pass"])
    assert wait_and_reap(finished, 60, "no-such-run") is False
    assert finished.returncode == 0
