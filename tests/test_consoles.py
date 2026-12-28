"""The streams the CLI prints to: any code page, and a width that suits who reads them."""

import io
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specguard.adapters.cli import app
from specguard.adapters.consoles import (
    PIPED_WIDTH,
    output_width,
    shown_on_terminal,
    stdout_console,
    tolerate_unencodable,
)
from tests.cli_helpers import WIDE, init_committed_spec

# The ANSI code page of a redirected stdout on Western European Windows.
WINDOWS = CliRunner(charset="cp1252")
GUESS = "retry ≤ 3 → fail"


def test_a_stream_of_any_code_page_escapes_what_it_cannot_encode() -> None:
    """Strict cp1252 raises on an arrow; once tolerant it writes the escape and carries on."""
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252")
    with pytest.raises(UnicodeEncodeError):
        stream.write("→")
    tolerate_unencodable(stream)
    stream.write("café → ok\ufffd")
    stream.flush()
    assert raw.getvalue() == b"caf\xe9 \\u2192 ok\\ufffd"


def test_a_stream_that_is_not_an_encoded_file_is_left_alone() -> None:
    """An in-memory text stream has no encoding to fail; there is nothing to reconfigure."""
    stream = io.StringIO()
    tolerate_unencodable(stream)
    stream.write("→")
    assert stream.getvalue() == "→"


@pytest.mark.parametrize(
    ("in_reach", "env", "width"),
    [
        (True, {}, None),
        (False, {"COLUMNS": "120"}, None),
        (False, {}, PIPED_WIDTH),
        (False, {"COLUMNS": "wide"}, PIPED_WIDTH),
    ],
)
def test_only_output_nobody_sized_gets_the_wide_default(
    in_reach: bool, env: dict[str, str], width: int | None
) -> None:
    """A terminal and a COLUMNS the reader set are measured by Rich; a bare pipe is wide."""
    assert output_width(in_reach, env) == width


class Terminal(io.StringIO):
    """A text stream that reports itself as an interactive terminal."""

    def isatty(self) -> bool:
        """Claim to be a terminal."""
        return True


def test_only_an_open_terminal_is_shown_on_one() -> None:
    """A pipe, a process started without stdout and a closed stdout have no width to measure."""
    closed = io.StringIO()
    closed.close()
    assert shown_on_terminal(Terminal())
    assert [shown_on_terminal(stream) for stream in (io.StringIO(), None, closed)] == [False] * 3


@pytest.mark.usefixtures("capsys")
def test_the_stdout_console_is_wide_in_a_pipe_and_obeys_columns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A captured stdout is no terminal, like the one of a CI job or an agent's shell."""
    monkeypatch.delenv("COLUMNS", raising=False)
    assert stdout_console().width == PIPED_WIDTH
    monkeypatch.setenv("COLUMNS", "91")
    # Rich keeps the last column of an old Windows console free.
    assert stdout_console().width == 91 - stdout_console().legacy_windows


def test_piped_output_on_a_windows_code_page_does_not_crash(git_repo: Path) -> None:
    """Logging and listing a guess with an arrow in it works; the arrow prints as an escape."""
    init_committed_spec(git_repo)
    result = WINDOWS.invoke(app, ["-C", str(git_repo), "assumptions", "--add", GUESS], env=WIDE)
    assert (result.exit_code, result.exception) == (0, None)
    assert "retry \\u2264 3 \\u2192 fail" in result.stdout


def test_json_survives_a_windows_code_page_unchanged(git_repo: Path) -> None:
    """--json is ASCII, so the same text parses back to the same characters everywhere."""
    init_committed_spec(git_repo)
    WINDOWS.invoke(app, ["-C", str(git_repo), "assumptions", "--add", GUESS], env=WIDE)
    result = WINDOWS.invoke(app, ["-C", str(git_repo), "check", "--json"], env=WIDE)
    assert result.stdout.isascii()
    assert json.loads(result.stdout)["assumptions"][0]["text"] == GUESS
