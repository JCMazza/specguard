"""Integration tests for SubprocessRunner using real child processes."""

import sys
from pathlib import Path

import pytest

from specguard.infrastructure.subprocess_runner import (
    EXIT_NOT_FOUND,
    EXIT_TIMEOUT,
    SubprocessRunner,
    _as_text,  # pyright: ignore[reportPrivateUsage]
)


@pytest.fixture
def runner(tmp_path: Path) -> SubprocessRunner:
    return SubprocessRunner(tmp_path)


def test_captures_stdout_stderr_and_exit(runner: SubprocessRunner) -> None:
    code = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"
    result = runner.run([sys.executable, "-c", code], timeout_s=10)
    assert (result.exit_code, result.stdout, result.stderr) == (3, "out\n", "err\n")
    assert result.ok is False


def test_runs_in_configured_cwd(tmp_path: Path, runner: SubprocessRunner) -> None:
    result = runner.run([sys.executable, "-c", "import os; print(os.getcwd())"], timeout_s=10)
    assert Path(result.stdout.strip()) == tmp_path


def test_shell_metacharacters_are_not_interpreted(runner: SubprocessRunner) -> None:
    result = runner.run([sys.executable, "-c", "import sys; print(sys.argv[1])", "$(id); |"], 10)
    assert result.stdout == "$(id); |\n"


def test_timeout_is_reported_not_raised(runner: SubprocessRunner) -> None:
    code = "import time, sys; print('partial', flush=True); time.sleep(5)"
    result = runner.run([sys.executable, "-c", code], timeout_s=0.5)
    assert result.timed_out is True
    assert result.exit_code == EXIT_TIMEOUT
    assert "partial" in result.stdout


def test_missing_executable_is_reported_not_raised(runner: SubprocessRunner) -> None:
    result = runner.run(["definitely-not-a-real-binary-xyz"], timeout_s=5)
    assert result.exit_code == EXIT_NOT_FOUND
    assert "cannot execute definitely-not-a-real-binary-xyz" in result.stderr


def test_empty_argv(runner: SubprocessRunner) -> None:
    result = runner.run([], timeout_s=5)
    assert (result.exit_code, result.stderr) == (EXIT_NOT_FOUND, "empty command")


@pytest.mark.parametrize(
    ("stream", "text"), [(b"caf\xc3\xa9\xff", "café�"), ("s", "s"), (None, "")]
)
def test_as_text_normalises_streams(stream: str | bytes | None, text: str) -> None:
    assert _as_text(stream) == text
