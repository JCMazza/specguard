"""Piped output: laid out to the terminal it is piped at, with log records left whole."""

import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specguard.adapters.cli import app
from specguard.adapters.cli_support import EXIT_ERROR
from specguard.adapters.consoles import terminal_in_reach
from tests.cli_helpers import INTENT, init_committed_spec
from tests.conftest import git

RUNNER = CliRunner()
# What Rich falls back to for a stream that is no terminal: narrower than the records below.
NARROW = {"COLUMNS": "80"}
PLAIN_RECORD = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} DEBUG specguard\.\S+: ")


@pytest.mark.parametrize(
    ("platform", "stdin", "stdout", "stderr", "in_reach"),
    [
        ("linux", True, False, False, True),
        ("darwin", False, False, True, True),
        ("linux", False, True, False, True),
        ("linux", False, False, False, False),
        ("win32", True, False, False, False),
        ("win32", False, False, True, True),
    ],
)
def test_a_terminal_on_any_stream_rich_asks_is_in_reach(
    platform: str, stdin: bool, stdout: bool, stderr: bool, in_reach: bool
) -> None:
    """`check | less` keeps the terminal's width; Rich on Windows does not ask standard input."""
    assert terminal_in_reach(platform, stdin=stdin, stdout=stdout, stderr=stderr) is in_reach


def test_a_log_record_on_a_piped_stderr_is_one_plain_line(git_repo: Path) -> None:
    """The record of a git call is wider than 80 columns and still is not folded."""
    init_committed_spec(git_repo)
    result = RUNNER.invoke(app, ["-C", str(git_repo), "-v", "check"], env=NARROW)
    records = [line for line in result.stderr.splitlines() if "'--numstat'" in line]
    assert records
    assert all(PLAIN_RECORD.match(record) for record in records)
    assert all(record.endswith(" (timeout 30.0s)") for record in records)
    assert "\x1b" not in result.stderr


def test_the_traceback_that_verbose_adds_keeps_its_own_lines(git_repo: Path) -> None:
    """A file named `specs` stops `init`; -v shows where, one frame per pair of lines."""
    (git_repo / "specs").write_text("not a directory\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "a file in the way")
    argv = ["-C", str(git_repo), "-v", "init", "calc", "-t", "calc.py", *INTENT]
    result = RUNNER.invoke(app, argv, env=NARROW)
    lines = result.stderr.splitlines()
    assert result.exit_code == EXIT_ERROR
    assert "Traceback (most recent call last):" in lines
    assert [line for line in lines if re.fullmatch(r'  File ".+error_boundary\.py", .+', line)]
