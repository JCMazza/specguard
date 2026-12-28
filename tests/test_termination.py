"""A signal that ends specguard ends the running command and what that command started."""

import os
import signal
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from specguard.infrastructure.process_kill import kill_marked
from specguard.infrastructure.run_marker import RUN_ID_VAR, marked_environment, new_run_id
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from specguard.infrastructure.termination import commands_end_with, kill_commands
from tests.process_helpers import (
    KEEP_ENVIRONMENT,
    LAUNCHER,
    alive,
    eventually_dead,
    read_pid,
    sleepers,
)


def _orphan(run_id: str, pid_file: Path) -> int:
    """Start a process marked run_id whose parent is gone; return its pid."""
    argv = [sys.executable, "-c", LAUNCHER, str(pid_file), "0", KEEP_ENVIRONMENT]
    subprocess.run(argv, env=marked_environment(os.environ, run_id), check=True)
    return read_pid(pid_file)


def test_running_commands_are_killed_with_the_strays_that_carry_their_run_id(
    tmp_path: Path,
) -> None:
    """A command below this process dies, and so does what it left outside its own tree."""
    run_id = new_run_id()
    (command,), stray = sleepers(run_id, 1), _orphan(run_id, tmp_path / "pid")
    kill_commands()
    assert eventually_dead(command.pid)
    assert eventually_dead(stray)
    command.wait()


def test_the_run_specguard_itself_belongs_to_is_left_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Under another specguard, only what is below this process dies, not its siblings."""
    outer = new_run_id()
    monkeypatch.setenv(RUN_ID_VAR, outer)
    (below,), sibling = sleepers(outer, 1), _orphan(outer, tmp_path / "pid")
    kill_commands()
    assert eventually_dead(below.pid)
    assert alive(sibling)
    # Windows shows a process's present environment, so this one would be killed as well.
    monkeypatch.delenv(RUN_ID_VAR)
    kill_marked(outer)
    below.wait()


def test_the_signal_is_raised_again_and_the_handlers_are_restored() -> None:
    """The commands are dead before the signal takes its default effect; unknown names pass."""
    before = signal.getsignal(signal.SIGTERM)
    (command,) = sleepers(new_run_id(), 1)
    raised: list[tuple[int, bool, bool]] = []

    def note(signum: int) -> None:
        """Note the signal, whether it would now end the process, and the command's fate."""
        default = signal.getsignal(signum) == signal.SIG_DFL
        raised.append((signum, default, eventually_dead(command.pid)))

    with commands_end_with("SIGTERM", "SIGNOPE", raise_signal=note):
        signal.raise_signal(signal.SIGTERM)
    assert raised == [(signal.SIGTERM, True, True)]
    assert signal.getsignal(signal.SIGTERM) == before
    command.wait()


def test_no_thread_starts_a_command_once_a_signal_ends_the_process(tmp_path: Path) -> None:
    """An MCP tool whose command was killed cannot go on to the next one of its spec."""
    argv = [sys.executable, "-c", "pass"]
    worker = threading.Thread(target=SubprocessRunner(tmp_path).run, args=(argv, 60))
    held_back: list[bool] = []

    def end(_signum: int) -> None:
        """Let a worker thread ask for a command where the process would end."""
        worker.start()
        worker.join(timeout=1)
        held_back.append(worker.is_alive())

    with commands_end_with("SIGTERM", raise_signal=end):
        signal.raise_signal(signal.SIGTERM)
    worker.join()
    assert held_back == [True]


def test_an_ignored_signal_stays_ignored() -> None:
    """Under nohup, or in the background of a script, the caller chose to ignore the signal."""
    before = signal.signal(signal.SIGTERM, signal.SIG_IGN)
    try:
        with commands_end_with("SIGTERM"):
            assert signal.getsignal(signal.SIGTERM) == signal.SIG_IGN
    finally:
        signal.signal(signal.SIGTERM, before)
