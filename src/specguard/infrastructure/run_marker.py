"""The run marker: how the processes a command started are recognised after it is over.

Every command carries a unique run id in its environment, which the processes it starts
inherit, so they can be found wherever they sit in the process table: detached,
re-parented or in another session. A process started with a cleaned environment does not
carry the marker.
"""

import secrets
from collections.abc import Mapping

import psutil

RUN_ID_VAR = "SPECGUARD_RUN_ID"


def new_run_id() -> str:
    """Return a random id that no other command run shares."""
    return secrets.token_hex(16)


def marked_environment(base: Mapping[str, str], run_id: str) -> Mapping[str, str]:
    """Return a copy of base that carries run_id, for the command about to start."""
    return {**base, RUN_ID_VAR: run_id}


def environment(process: psutil.Process) -> Mapping[str, str]:
    """Return the environment process started with, or an empty one if it cannot be read.

    Empty answers for a process that is gone, that the OS does not let us inspect, or
    that is so young that it has no environment yet.
    """
    try:
        return process.environ()
    except Exception:
        # Not only psutil.Error: on macOS a process that is just exiting now and then ends
        # in a SystemError. One unreadable process must not end the user's command.
        return {}
