"""Cleanup by run marker: which processes carry it, and that an interrupt still cleans up."""

import os
import subprocess
import sys
from pathlib import Path

import psutil
import pytest

from specguard.infrastructure.process_tree import kill_all, wait_and_reap
from specguard.infrastructure.run_marker import (
    RUN_ID_VAR,
    marked,
    marked_environment,
    marker_of,
    new_run_id,
)
from tests.process_helpers import KEEP_ENVIRONMENT, LAUNCHER, eventually, eventually_dead, read_pid

SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]


class Interrupted(subprocess.Popen[bytes]):
    """A command whose first wait is cut short, the way Ctrl+C cuts Popen.wait short."""

    interrupts_left = 1

    def wait(self, timeout: float | None = None) -> int:
        """Raise KeyboardInterrupt once, then wait as usual."""
        if self.interrupts_left:
            self.interrupts_left -= 1
            raise KeyboardInterrupt
        return super().wait(timeout)


def _pids(run_id: str) -> set[int]:
    """Return the pids of the processes that carry run_id."""
    return {process.pid for process in marked(run_id)}


def _stop(proc: subprocess.Popen[bytes], run_id: str) -> None:
    """Kill proc and whatever else carries run_id (a venv launcher starts the interpreter)."""
    proc.kill()
    proc.wait()
    kill_all(marked(run_id))


def test_run_ids_are_unique_and_the_marker_is_added_to_a_copy() -> None:
    """Each id is 32 random hex digits; marking replaces one variable in a copy of the base."""
    first, second = new_run_id(), new_run_id()
    base = {"PATH": "/bin", RUN_ID_VAR: "outer"}
    assert first != second
    assert (len(first), set(first) <= set("0123456789abcdef")) == (32, True)
    assert marked_environment(base, first) == {"PATH": "/bin", RUN_ID_VAR: first}
    assert base[RUN_ID_VAR] == "outer"


def test_marked_finds_exactly_the_processes_that_carry_the_run_id() -> None:
    """A process is recognised by its own run id, not by another command's."""
    ours, theirs = new_run_id(), new_run_id()
    mine = subprocess.Popen(SLEEP, env=marked_environment(os.environ, ours))
    other = subprocess.Popen(SLEEP, env=marked_environment(os.environ, theirs))
    try:
        assert eventually(lambda: mine.pid in _pids(ours) and other.pid in _pids(theirs))
        assert not {other.pid, os.getpid()} & _pids(ours)
    finally:
        _stop(mine, ours)
        _stop(other, theirs)


def test_a_process_that_is_gone_carries_no_marker() -> None:
    """Reading the environment of a finished process answers None; it never raises."""
    run_id = new_run_id()
    proc = subprocess.Popen(SLEEP, env=marked_environment(os.environ, run_id))
    process = psutil.Process(proc.pid)
    try:
        assert eventually(lambda: marker_of(process) == run_id)
    finally:
        _stop(proc, run_id)
    assert marker_of(process) is None


def test_interrupt_kills_the_command_and_the_child_no_scan_saw(tmp_path: Path) -> None:
    """Ctrl+C while waiting is raised again after the command and its child were killed."""
    run_id, pid_file = new_run_id(), tmp_path / "child.pid"
    argv = [sys.executable, "-c", LAUNCHER, str(pid_file), "60", KEEP_ENVIRONMENT]
    proc = Interrupted(argv, env=marked_environment(os.environ, run_id))
    child = read_pid(pid_file)
    with pytest.raises(KeyboardInterrupt):
        wait_and_reap(proc, 60, run_id)
    assert proc.returncode not in {None, 0}
    assert eventually_dead(child)
    assert eventually(lambda: not _pids(run_id))
