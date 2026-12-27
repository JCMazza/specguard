"""A real `specguard check` that is ended by a signal while its command runs."""

import subprocess
import sys
from pathlib import Path

from tests.cli_helpers import INTENT, run_as_person, run_cli
from tests.process_helpers import eventually_dead, read_pid

# Runs `specguard -C argv[1] check` and sends that process alone a SIGTERM as soon as the
# check command has written the file argv[2]. It raises the signal itself, because Windows
# has no way to deliver one from outside.
SIGNALLED_CHECK = """
import pathlib, signal, sys, threading, time
from specguard.adapters.cli import app

def interrupt() -> None:
    while not pathlib.Path(sys.argv[2]).is_file():
        time.sleep(0.05)
    signal.raise_signal(signal.SIGTERM)

threading.Thread(target=interrupt, daemon=True).start()
app(["-C", sys.argv[1], "check"])
"""


def test_a_check_ended_by_a_signal_leaves_no_command_running(git_repo: Path) -> None:
    """SIGTERM sent to `specguard check` alone also ends the command it was waiting for."""
    pid_file = git_repo / "pid"
    (git_repo / "hold.py").write_text(
        "import os, pathlib, time\n"
        "pathlib.Path('new').write_text(str(os.getpid()))\n"
        "pathlib.Path('new').rename('pid')\n"
        "time.sleep(60)\n",
        encoding="utf-8",
    )
    command = f'"{sys.executable}" hold.py'
    init = ("init", "hold", "-t", "hold.py", *INTENT, "--allow-dirty", "--check-cmd", command)
    assert run_cli(git_repo, *init)[0] == run_as_person(git_repo, "approve", "--yes")[0] == 0
    check = [sys.executable, "-c", SIGNALLED_CHECK, str(git_repo), str(pid_file)]
    assert subprocess.run(check, check=False, capture_output=True).returncode not in {0, 1, 2}
    assert eventually_dead(read_pid(pid_file))
