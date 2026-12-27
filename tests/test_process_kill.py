"""The order in which processes are killed: parents before the children they wait for."""

import os
import subprocess

import psutil

from specguard.infrastructure.process_kill import birth_order, kill_all, kill_marked
from specguard.infrastructure.run_marker import new_run_id
from tests.process_helpers import SLEEP, ScriptedTable, alive, eventually_dead, sleepers


class Recorded(psutil.Process):
    """A handle that claims a scripted start time and notes that time when it is killed."""

    def __init__(self, pid: int, born: float | None, kills: list[float | None]) -> None:
        """Create a handle on pid that claims to have started at born (None: unreadable)."""
        super().__init__(pid)
        self.born, self._kills = born, kills

    def create_time(self) -> float:
        """Return the scripted start time, or refuse the way a protected process does."""
        if self.born is None:
            raise psutil.AccessDenied(self.pid)
        return self.born

    def kill(self) -> None:
        """Note the kill, then kill the process."""
        self._kills.append(self.born)
        super().kill()


def test_processes_are_killed_oldest_first_and_unreadable_ages_before_them() -> None:
    """A parent, being older, dies before its child; an age nobody may read counts as oldest."""
    kills: list[float | None] = []
    procs = [subprocess.Popen(SLEEP) for _ in range(3)]
    ages = (30.0, None, 10.0)
    kill_all([Recorded(proc.pid, born, kills) for proc, born in zip(procs, ages, strict=True)])
    assert kills == [None, 10.0, 30.0]
    assert all(eventually_dead(proc.pid) for proc in procs)
    assert alive(os.getpid())
    for proc in procs:
        proc.wait()


def test_equal_ages_are_settled_by_pid() -> None:
    """The sort key is the start time, then the pid; an unreadable start time counts as 0."""
    me = psutil.Process()
    assert birth_order(me) == (me.create_time(), os.getpid())
    assert birth_order(Recorded(os.getpid(), None, [])) == (0.0, os.getpid())


def test_what_one_look_finds_is_killed_oldest_first() -> None:
    """The sweep kills by age, not in the order in which the table lists the processes."""
    run_id = new_run_id()
    kills: list[float | None] = []
    procs = sleepers(run_id, 2)
    # The sweep meets the younger one first.
    ages = (2.0, 1.0)
    handles = [Recorded(proc.pid, born, kills) for proc, born in zip(procs, ages, strict=True)]
    table = ScriptedTable(handles, handles)
    kill_marked(run_id, table.pids, table.open)
    assert kills == [1.0, 2.0]
    assert all(eventually_dead(proc.pid) for proc in procs)
    for proc in procs:
        proc.wait()
    kill_marked(run_id)
