"""Integration tests for SubprocessRunner using real child processes."""

import os
import sys
from pathlib import Path

import pytest

from specguard.infrastructure.run_marker import RUN_ID_VAR
from specguard.infrastructure.subprocess_runner import (
    EXIT_NOT_FOUND,
    EXIT_TIMEOUT,
    SubprocessRunner,
)

PRINT_RUN_ID = f"import os; print(os.environ[{RUN_ID_VAR!r}])"


@pytest.fixture
def runner(tmp_path: Path) -> SubprocessRunner:
    """Provide a runner rooted in a temporary directory."""
    return SubprocessRunner(tmp_path)


def test_captures_stdout_stderr_and_exit(runner: SubprocessRunner) -> None:
    """Both streams and the exit code are captured."""
    code = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"
    result = runner.run([sys.executable, "-c", code], timeout_s=10)
    assert (result.exit_code, result.stdout, result.stderr) == (3, "out\n", "err\n")
    assert result.ok is False


def test_runs_in_configured_cwd(tmp_path: Path, runner: SubprocessRunner) -> None:
    """Commands run in the configured directory (compared after resolving symlinks)."""
    result = runner.run([sys.executable, "-c", "import os; print(os.getcwd())"], timeout_s=10)
    assert Path(result.stdout.strip()).resolve() == tmp_path.resolve()


def test_output_is_decoded_as_utf8_regardless_of_locale(runner: SubprocessRunner) -> None:
    """UTF-8 output decodes correctly and invalid bytes become U+FFFD instead of raising."""
    code = "import sys; sys.stdout.buffer.write(b'caf\\xc3\\xa9 \\xff')"
    result = runner.run([sys.executable, "-c", code], timeout_s=10)
    assert result.stdout == "caf\u00e9 \ufffd"


def test_shell_metacharacters_are_not_interpreted(runner: SubprocessRunner) -> None:
    """No shell is involved, so substitutions and pipes arrive verbatim."""
    result = runner.run([sys.executable, "-c", "import sys; print(sys.argv[1])", "$(id); |"], 10)
    assert result.stdout == "$(id); |\n"


def test_timeout_is_reported_not_raised(runner: SubprocessRunner) -> None:
    """A hanging command is killed and flagged, however far it got before the deadline."""
    result = runner.run([sys.executable, "-c", "import time; time.sleep(60)"], timeout_s=0.5)
    assert (result.timed_out, result.exit_code) == (True, EXIT_TIMEOUT)


def test_each_command_carries_its_own_run_id(runner: SubprocessRunner) -> None:
    """A command finds a fresh 32-digit run id in the environment it inherits."""
    ids = [runner.run([sys.executable, "-c", PRINT_RUN_ID], 30).stdout.strip() for _ in range(2)]
    assert ids[0] != ids[1]
    assert [len(run_id) for run_id in ids] == [32, 32]


def test_run_id_source_is_injected_and_marks_a_given_environment(tmp_path: Path) -> None:
    """The injected source decides each id, and an explicit environment is marked as well."""
    ids = iter(["run-1", "run-2"])
    env = {**os.environ, "EXTRA": "kept", RUN_ID_VAR: "outer"}
    runner = SubprocessRunner(tmp_path, env=env, run_id_source=lambda: next(ids))
    code = f"{PRINT_RUN_ID}; print(os.environ['EXTRA'])"
    outputs = [runner.run([sys.executable, "-c", code], 30).stdout for _ in range(2)]
    assert outputs == ["run-1\nkept\n", "run-2\nkept\n"]
    assert env[RUN_ID_VAR] == "outer"


def test_missing_executable_is_reported_not_raised(runner: SubprocessRunner) -> None:
    """An unknown program yields exit 127 and one line saying whose PATH was searched.

    The line states where the program was sought and gives no advice, because it is
    quoted for invariant commands and for git alike.
    """
    result = runner.run(["definitely-not-a-real-binary-xyz"], timeout_s=5)
    assert result.exit_code == EXIT_NOT_FOUND
    assert result.stderr == (
        "definitely-not-a-real-binary-xyz: command not found on the PATH of the specguard "
        "process, whose relative entries are skipped"
    )


def test_unstartable_explicit_path_is_reported_not_raised(
    tmp_path: Path, runner: SubprocessRunner
) -> None:
    """An explicit path that the OS refuses to execute yields exit 127 with the reason."""
    (tmp_path / "notes.txt").write_text("not a program\n", encoding="utf-8")
    result = runner.run([str(tmp_path / "notes.txt")], timeout_s=5)
    assert result.exit_code == EXIT_NOT_FOUND
    assert result.stderr.startswith(f"cannot execute {tmp_path / 'notes.txt'}")


def test_commands_never_inherit_stdin(runner: SubprocessRunner) -> None:
    """Children read EOF from stdin, so they can't steal or block on MCP protocol frames."""
    code = "import sys; print(repr(sys.stdin.read()))"
    assert runner.run([sys.executable, "-c", code], timeout_s=10).stdout == "''\n"


def test_empty_argv(runner: SubprocessRunner) -> None:
    """An empty argv is rejected without spawning anything."""
    result = runner.run([], timeout_s=5)
    assert (result.exit_code, result.stderr) == (EXIT_NOT_FOUND, "empty command")
