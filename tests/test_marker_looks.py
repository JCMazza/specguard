"""How often the marker sweep reads the process table, and which processes it reads again."""

import logging
import os
import subprocess
import sys

import psutil
import pytest

from specguard.infrastructure.process_kill import MAX_LOOKS, MIN_LOOKS, kill_marked
from specguard.infrastructure.run_marker import new_run_id
from tests.process_helpers import ScriptedTable, alive, eventually_dead, sleepers


class Unready(psutil.Process):
    """A handle whose environment reads as empty at first, as it does in the middle of exec."""

    empty_reads = 0
    reads = 0

    def environ(self) -> dict[str, str]:
        """Count the read; answer with nothing while empty reads are left, then truthfully."""
        self.reads += 1
        return {} if self.reads <= self.empty_reads else super().environ()


class Broken(psutil.Process):
    """A handle that fails the way psutil does on macOS when a process is just exiting."""

    def environ(self) -> dict[str, str]:
        """Raise what the C extension raises there."""
        msg = "<built-in function proc_environ> returned a result with an exception set"
        raise SystemError(msg)


def test_a_process_that_psutil_fails_to_read_does_not_stop_the_sweep() -> None:
    """It counts as unreadable, and the marked process after it is still killed."""
    run_id = new_run_id()
    (proc,) = sleepers(run_id, 1)
    looks = [Broken(os.getpid()), psutil.Process(proc.pid)]
    table = ScriptedTable(looks, looks[:1], looks[:1])
    kill_marked(run_id, table.pids, table.open)
    assert eventually_dead(proc.pid)
    proc.wait()


def test_looks_go_on_while_marked_processes_turn_up_and_end_on_a_quiet_one() -> None:
    """A process that only shows up in the third look is killed; the fourth finds none."""
    run_id = new_run_id()
    procs = sleepers(run_id, 2)
    second, third = (psutil.Process(proc.pid) for proc in procs)
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    quiet = [psutil.Process(os.getpid()), psutil.Process(gone.pid)]
    gone.wait()
    late = [*quiet, second, third]
    table = ScriptedTable(quiet, [*quiet, second], late, late)
    kill_marked(run_id, table.pids, table.open)
    assert eventually_dead(second.pid)
    assert eventually_dead(third.pid)
    assert table.unused == 0
    assert MIN_LOOKS == 2
    for proc in procs:
        proc.wait()
    kill_marked(run_id)


def test_the_sweep_gives_up_on_a_run_that_keeps_starting_processes(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """After MAX_LOOKS looks that each found a new process, the next one is left, with a warning."""
    run_id = new_run_id()
    procs = sleepers(run_id, MAX_LOOKS + 1)
    handles = [psutil.Process(proc.pid) for proc in procs]
    table = ScriptedTable(*(handles[:count] for count in range(1, MAX_LOOKS + 2)))
    with caplog.at_level(logging.WARNING, logger="specguard"):
        kill_marked(run_id, table.pids, table.open)
    assert all(eventually_dead(proc.pid) for proc in procs[:MAX_LOOKS])
    assert (table.unused, alive(procs[-1].pid), MAX_LOOKS) == (1, True, 8)
    assert "kept appearing through 8 looks" in caplog.text
    assert f"SPECGUARD_RUN_ID={run_id} in its environment" in caplog.text
    kill_marked(run_id)
    for proc in procs:
        proc.wait()


def test_only_a_process_without_a_readable_environment_is_read_again() -> None:
    """A process caught before it has an environment is read by the next look, and killed.

    A process whose environment was read is skipped from then on, which keeps a further
    look cheap.
    """
    run_id = new_run_id()
    (proc,) = sleepers(run_id, 1)
    young, settled = Unready(proc.pid), Unready(os.getpid())
    young.empty_reads = 1
    table = ScriptedTable(*[[young, settled]] * 3)
    kill_marked(run_id, table.pids, table.open)
    assert eventually_dead(proc.pid)
    assert (young.reads, settled.reads, table.unused) == (2, 1, 0)
    proc.wait()
    kill_marked(run_id)
