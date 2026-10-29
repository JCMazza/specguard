"""Integration tests for SubprocessRunner using real child processes."""

import sys
from pathlib import Path

import pytest

from specguard.infrastructure.subprocess_runner import (
    EXIT_NOT_FOUND,
    EXIT_TIMEOUT,
    SubprocessRunner,
    read_tail,
)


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
    """A hanging command is killed, flagged, and keeps its partial output."""
    code = "import time, sys; print('partial', flush=True); time.sleep(5)"
    result = runner.run([sys.executable, "-c", code], timeout_s=0.5)
    assert result.timed_out is True
    assert result.exit_code == EXIT_TIMEOUT
    assert "partial" in result.stdout


def test_missing_executable_is_reported_not_raised(runner: SubprocessRunner) -> None:
    """An unknown program yields exit 127 without spawning anything."""
    result = runner.run(["definitely-not-a-real-binary-xyz"], timeout_s=5)
    assert result.exit_code == EXIT_NOT_FOUND
    assert result.stderr == "command not found on PATH: definitely-not-a-real-binary-xyz"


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


def test_output_is_capped_to_the_last_bytes(tmp_path: Path) -> None:
    """Huge output keeps only its tail (bounded memory), with a truncation note."""
    code = "import sys; sys.stdout.write('x' * 5000 + 'END')"
    result = SubprocessRunner(tmp_path, max_output_bytes=100).run(
        [sys.executable, "-c", code], timeout_s=10
    )
    assert result.stdout.startswith("[... 4903 earlier bytes truncated ...]\n")
    assert result.stdout.endswith("xEND")


@pytest.mark.parametrize(
    ("raw", "limit", "text"),
    [
        (b"caf\xc3\xa9\xff", 100, "caf\u00e9\ufffd"),
        (b"", 10, ""),
        (b"abcdef", 3, "[... 3 earlier bytes truncated ...]\ndef"),
        (b"a\r\nb\rc\n", 100, "a\nb\nc\n"),
    ],
)
def test_read_tail(tmp_path: Path, raw: bytes, limit: int, text: str) -> None:
    """Streams decode as UTF-8 with replacement and keep only their last `limit` bytes."""
    with (tmp_path / "stream").open("w+b") as stream:
        stream.write(raw)
        assert read_tail(stream, limit) == text
