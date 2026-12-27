"""End the running commands when a signal ends specguard itself.

Python turns only Ctrl+C into an exception, which lets a cleanup that is waiting for a
command run. Any other ending signal stops the interpreter where it stands, and the
command runs on. The MCP server needs this for Ctrl+C too: its tools run in worker
threads, which an exception in the main thread does not reach.

SIGKILL, and a process ended from outside on Windows, leave no chance to clean up. Nor is a
process found that lost its parent and whose command was already over when the signal came.
"""

import contextlib
import functools
import os
import signal
import threading
from collections.abc import Callable, Generator
from types import FrameType

from specguard.infrastructure.process_kill import kill_all, kill_marked
from specguard.infrastructure.process_tree import descendants
from specguard.infrastructure.run_marker import RUN_ID_VAR, environment

# Held while a command is being started, and for good once a signal ends the process: a
# worker thread whose command was just killed must not start the next one. Reentrant,
# because the signal may arrive while the main thread itself is starting a command.
STARTING = threading.RLock()


def kill_commands() -> None:
    """Kill every process below this one, and those that carry the run id of one of them."""
    # When specguard runs under specguard, a child that is just being created still has
    # this process's own environment, whose run id also marks the processes around us.
    own = os.environ.get(RUN_ID_VAR, "")
    commands = descendants(os.getpid())
    run_ids = {environment(process).get(RUN_ID_VAR, own) for process in commands} - {own}
    kill_all(commands)
    for run_id in run_ids:
        kill_marked(run_id)


def _end(raise_signal: Callable[[int], None], signum: int, _frame: FrameType | None) -> None:
    """Kill the running commands, then let signum take its default effect."""
    with STARTING:
        # The default is restored last: `timeout` sends SIGTERM twice, and the second one
        # must not cut the cleanup short.
        try:
            kill_commands()
        finally:
            signal.signal(signum, signal.SIG_DFL)
            raise_signal(signum)


@contextlib.contextmanager
def commands_end_with(
    *names: str, raise_signal: Callable[[int], None] = signal.raise_signal
) -> Generator[None]:
    """Kill the running commands before one of the named signals ends this process.

    Must be entered in the main thread. A signal that is ignored stays ignored, as under
    nohup, and a name this OS does not have is skipped.

    Args:
        names: Signal names such as "SIGTERM".
        raise_signal: Delivers the signal again, with its default effect restored.
    """
    known = [signal.Signals[name] for name in names if name in signal.Signals.__members__]
    handled = {s: old for s in known if (old := signal.getsignal(s)) not in {signal.SIG_IGN, None}}
    for signum in handled:
        signal.signal(signum, functools.partial(_end, raise_signal))
    try:
        yield
    finally:
        for signum, old in handled.items():
            signal.signal(signum, old)
