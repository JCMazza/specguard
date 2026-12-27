"""Cleanup by run marker: which processes it kills, and that an interrupt still cleans up."""

import os
import subprocess
import sys
from pathlib import Path

import psutil
import pytest

from specguard.infrastructure.process_kill import kill_marked
from specguard.infrastructure.process_tree import wait_and_reap
from specguard.infrastructure.run_marker import (
    RUN_ID_VAR,
    environment,
    marked_environment,
    new_run_id,
)
from tests.process_helpers import (
    KEEP_ENVIRONMENT,
    LAUNCHER,
    alive,
    eventually,
    eventually_dead,
    marked_pids,
    read_pid,
    sleepers,
)


class Interrupted(subprocess.Popen[bytes]):
    """A command whose first wait is cut short, the way Ctrl+C cuts Popen.wait short."""

    interrupts_left = 1

    def wait(self, timeout: float | None = None) -> int:
        """Raise KeyboardInterrupt once, then wait as usual."""
        if self.interrupts_left:
            self.interrupts_left -= 1
            raise KeyboardInterrupt
        return super().wait(timeout)


def test_run_ids_are_unique_and_the_marker_is_added_to_a_copy() -> None:
    """Each id is 32 random hex digits; marking replaces one variable in a copy of the base."""
    first, second = new_run_id(), new_run_id()
    base = {"PATH": "/bin", RUN_ID_VAR: "outer"}
    assert first != second
    assert (len(first), set(first) <= set("0123456789abcdef")) == (32, True)
    assert marked_environment(base, first) == {"PATH": "/bin", RUN_ID_VAR: first}
    assert base[RUN_ID_VAR] == "outer"


def test_only_processes_that_carry_the_run_id_are_killed() -> None:
    """A process is recognised by its own run id; another command's processes live on."""
    ours, theirs = new_run_id(), new_run_id()
    (mine,), (other,) = sleepers(ours, 1), sleepers(theirs, 1)
    try:
        kill_marked(ours)
        assert eventually_dead(mine.pid)
        assert alive(other.pid)
        assert alive(os.getpid())
    finally:
        kill_marked(theirs)
        mine.wait()
        other.wait()


def test_the_environment_of_a_gone_process_reads_as_empty() -> None:
    """A finished process has no environment left to inspect, and asking never raises."""
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    handle = psutil.Process(proc.pid)
    proc.wait()
    assert environment(handle) == {}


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
    assert eventually(lambda: not marked_pids(run_id))
