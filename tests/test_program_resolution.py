"""How the runner finds a command's program: under its own directory, and visibly."""

import logging
import os
import sys
from pathlib import Path

import pytest

from specguard.infrastructure.executables import resolve_program
from specguard.infrastructure.subprocess_runner import SubprocessRunner

# The interpreter as a path relative to the directory two levels above it: bin/python in
# a POSIX virtual environment, Scripts\\python.exe in a Windows one.
HOME = Path(sys.executable).parent.parent
RELATIVE_PYTHON = str(Path(sys.executable).relative_to(HOME))
PRINT_CWD = "import os; print(os.getcwd())"


def _ran_in(directory: Path, stdout: str) -> bool:
    """Return True if stdout is the path of directory, compared after resolving links."""
    return Path(stdout.strip()).resolve() == directory.resolve()


def test_relative_program_is_found_under_the_runner_directory() -> None:
    """A program path with a directory part does not depend on where the caller stands."""
    result = SubprocessRunner(HOME).run([RELATIVE_PYTHON, "-c", PRINT_CWD], timeout_s=30)
    assert result.exit_code == 0
    assert _ran_in(HOME, result.stdout)


def test_relative_runner_directory_is_applied_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """A runner given a relative directory still finds a relative program inside it."""
    monkeypatch.chdir(HOME.parent)
    runner = SubprocessRunner(Path(HOME.name))
    result = runner.run([RELATIVE_PYTHON, "-c", PRINT_CWD], timeout_s=30)
    assert result.exit_code == 0
    assert _ran_in(HOME, result.stdout)


def test_resolved_executable_is_logged_at_debug_level(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The debug log names the file that ran, not only the name the command gave."""
    name = Path(sys.executable).name
    resolved = resolve_program(name, tmp_path, os.environ)
    with caplog.at_level(logging.DEBUG, logger="specguard"):
        SubprocessRunner(tmp_path).run([name, "-c", "pass"], timeout_s=30)
    assert resolved is not None
    assert Path(resolved).is_absolute()
    assert f"as {resolved} (timeout 30.0s)" in caplog.text
