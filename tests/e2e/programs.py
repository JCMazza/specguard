"""The installed programs, started the way a shell starts them.

Nothing here imports specguard. Each journey runs the console scripts of the environment
that runs the suite, so the entry points, the argument parsing, the exit codes and the
state directory are the real ones.
"""

import subprocess
import sys
import sysconfig
from dataclasses import dataclass
from pathlib import Path

from tests.e2e.sandbox import Sandbox, environment

# Generous on purpose: a cold start on a loaded CI runner takes seconds, and only a
# program that hangs takes this long.
TIMEOUT_S = 120
# Stands in for the terminal a person approves at. Only that person's command is given it.
PERSON = {"SPECGUARD_ALLOW_HEADLESS_APPROVAL": "1"}


@dataclass(frozen=True)
class Ran:
    """How one run of a program ended.

    Attributes:
        code: Its exit code.
        out: What it wrote to standard output.
        err: What it wrote to standard error.
    """

    code: int
    out: str
    err: str


def installed(name: str) -> Path:
    """Return the console script called name in the environment that runs the suite.

    It lies next to the interpreter. PATH is not searched: it may hold another release of
    specguard, or none.
    """
    suffix = str(sysconfig.get_config_var("EXE") or "")
    script = Path(sys.executable).parent / (name + suffix)
    assert script.is_file(), f"{script} is missing: install the project first (uv sync)"
    return script


def specguard(
    sandbox: Sandbox, *args: str, person: bool = False, stdin: int = subprocess.DEVNULL
) -> Ran:
    """Run the installed `specguard` in the project directory.

    Args:
        sandbox: Where to run it.
        *args: Its command line.
        person: Whether the run stands for the person at their terminal, who may approve.
        stdin: Its standard input; by default the null device, as an agent's shell gives it.
    """
    done = subprocess.run(
        [str(installed("specguard")), *args],
        cwd=sandbox.project,
        env=environment(sandbox) | (PERSON if person else {}),
        stdin=stdin,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=TIMEOUT_S,
        check=False,
    )
    return Ran(code=done.returncode, out=done.stdout, err=done.stderr)


def git(sandbox: Sandbox, *args: str) -> str:
    """Run git in the project directory, failing the test if git fails; return its output."""
    done = subprocess.run(
        ["git", *args],
        cwd=sandbox.project,
        env=environment(sandbox),
        check=True,
        capture_output=True,
        encoding="utf-8",
        timeout=TIMEOUT_S,
    )
    return done.stdout
