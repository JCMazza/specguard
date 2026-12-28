"""A look settles the sweep only if it read every process that appeared since the look before."""

import logging
import os
import subprocess

import psutil
import pytest

from specguard.infrastructure.process_kill import MAX_LOOKS, kill_marked
from specguard.infrastructure.run_marker import new_run_id
from tests.process_helpers import SLEEP, ScriptedTable, eventually_dead, sleepers

# The scripted table opens no handle for a bare pid, so any number stands for a process
# that was listed and gone before its turn came.
GONE = 100_000_000


class Traced(psutil.Process):
    """A handle that notes when its environment is read."""

    def __init__(self, pid: int, events: list[tuple[str, int]]) -> None:
        """Create a handle on pid that appends its reads to events."""
        super().__init__(pid)
        self._events = events

    def environ(self) -> dict[str, str]:
        """Note the read, then answer truthfully."""
        self._events.append(("read", self.pid))
        return super().environ()


def _ended() -> psutil.Process:
    """Return a handle on a process that has ended, whose environment reads as empty."""
    proc = subprocess.Popen(SLEEP)
    handle = psutil.Process(proc.pid)
    proc.kill()
    proc.wait()
    return handle


def test_a_look_that_could_not_read_a_newcomer_is_followed_by_another() -> None:
    """A marked process that turns up after two looks without one is still found and killed.

    The second look lists a pid that is gone before it can be opened, the third a process
    that cannot be read: either may have started something, so neither ends the sweep.
    """
    run_id = new_run_id()
    (proc,) = sleepers(run_id, 1)
    me, dead, late = psutil.Process(os.getpid()), _ended(), psutil.Process(proc.pid)
    table = ScriptedTable([me], [me, GONE], [me, dead], [me, dead, late], [me, dead])
    kill_marked(run_id, table.pids, table.open)
    assert eventually_dead(proc.pid)
    assert table.unused == 0
    proc.wait()


def test_only_processes_that_appeared_since_the_look_before_keep_the_sweep_going() -> None:
    """Two looks are enough when nothing new is left unread.

    What stays unreadable, as other users' processes do on every machine, costs no extra
    look, and neither does a process that an earlier look read and that has ended since.
    """
    others = new_run_id()
    (proc,) = sleepers(others, 1)
    stays = [psutil.Process(os.getpid()), _ended(), GONE]
    table = ScriptedTable([*stays, psutil.Process(proc.pid)], [*stays, proc.pid], stays)
    kill_marked(new_run_id(), table.pids, table.open)
    assert table.unused == 1
    kill_marked(others)
    proc.wait()


@pytest.mark.parametrize(("strays", "level"), [(0, logging.DEBUG), (1, logging.WARNING)])
def test_the_sweep_gives_up_when_unreadable_processes_keep_appearing(
    caplog: pytest.LogCaptureFixture, strays: int, level: int
) -> None:
    """New processes that nobody could read only earn a warning after a marked one."""
    run_id = new_run_id()
    procs = sleepers(run_id, strays)
    seen = [psutil.Process(pid) for pid in (os.getpid(), *(proc.pid for proc in procs))]
    table = ScriptedTable(*([*seen, *range(GONE, GONE + count)] for count in range(MAX_LOOKS + 1)))
    with caplog.at_level(logging.DEBUG, logger="specguard"):
        kill_marked(run_id, table.pids, table.open)
    assert table.unused == 1
    assert f"SPECGUARD_RUN_ID={run_id} in its environment" in caplog.text
    assert caplog.records[-1].levelno == level
    for proc in procs:
        proc.wait()


def test_newcomers_come_first_and_each_process_is_read_as_soon_as_it_is_opened() -> None:
    """A process that appeared since the look before is opened and read before the others.

    It may be gone a millisecond later, and opening every process takes longer than that.
    """
    others, events = new_run_id(), list[tuple[str, int]]()
    procs = sleepers(others, 2)
    me, old, new = (Traced(pid, events) for pid in (os.getpid(), *(p.pid for p in procs)))
    table = ScriptedTable([me, old], [me, old, new])

    def opened(pid: int) -> psutil.Process:
        """Note that pid is opened."""
        events.append(("open", pid))
        return table.open(pid)

    kill_marked(new_run_id(), table.pids, opened)
    assert events[:4] == [("open", me.pid), ("read", me.pid), ("open", old.pid), ("read", old.pid)]
    assert events[4:] == [("open", new.pid), ("read", new.pid), ("open", me.pid), ("open", old.pid)]
    kill_marked(others)
    for proc in procs:
        proc.wait()
