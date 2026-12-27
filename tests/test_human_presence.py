"""When the CLI takes an approval as a person's own decision: pure rules, no real terminal."""

import io
import os
import sys
from pathlib import Path

import pytest

from specguard.adapters.cli_support import HEADLESS_APPROVAL_ENV, confirmed, human_present
from specguard.adapters.terminal import console_input, is_terminal, reader_name


class Terminal(io.StringIO):
    """A text stream that reports itself as an interactive terminal."""

    def isatty(self) -> bool:
        """Claim to be a terminal."""
        return True


class CharacterDevice(io.RawIOBase):
    """A raw reader whose isatty() says yes, as a terminal's and Windows' NUL device's both do."""

    def readable(self) -> bool:
        """Allow a buffered reader on top."""
        return True

    def isatty(self) -> bool:
        """Claim to be a terminal."""
        return True


class _WindowsConsoleIO(CharacterDevice):
    """Named as the reader CPython puts under standard input at a Windows console."""


def _stdin_over(raw: io.RawIOBase) -> io.TextIOWrapper:
    """Build a text stream the way Python builds sys.stdin over a raw reader."""
    return io.TextIOWrapper(io.BufferedReader(raw))


def _closed() -> io.StringIO:
    """Return a text stream that has been closed."""
    stream = io.StringIO()
    stream.close()
    return stream


def test_a_person_is_present_at_a_terminal_or_by_the_exact_override() -> None:
    """Only a terminal on stdin, or the override set to exactly 1, counts as a person."""
    near_misses = [{}, *({HEADLESS_APPROVAL_ENV: value} for value in ("0", "", "true", "yes"))]
    assert [human_present(False, env) for env in near_misses] == [False] * 5
    assert human_present(True, {})
    assert human_present(False, {HEADLESS_APPROVAL_ENV: "1"})


@pytest.mark.parametrize("platform", ["linux", "darwin", "win32"])
def test_only_an_open_terminal_stream_is_a_terminal(platform: str) -> None:
    """A pipe, a process started without stdin and a closed stdin are all 'nobody there'."""
    nobody = (io.StringIO("y\n"), None, _closed())
    assert [is_terminal(stream, platform) for stream in nobody] == [False] * 3


@pytest.mark.parametrize(
    ("platform", "isatty", "reader", "console"),
    [
        ("linux", True, "FileIO", True),
        ("darwin", True, "FileIO", True),
        ("win32", True, "_WindowsConsoleIO", True),
        ("win32", True, "FileIO", False),
        ("win32", True, "NoneType", False),
        ("linux", False, "FileIO", False),
        ("win32", False, "_WindowsConsoleIO", False),
    ],
)
def test_on_windows_a_terminal_must_also_be_read_as_a_console(
    platform: str, isatty: bool, reader: str, console: bool
) -> None:
    """isatty() settles it everywhere but Windows, where NUL passes it and only a console counts."""
    assert console_input(platform, isatty, reader) is console


def test_the_null_device_of_windows_is_not_a_terminal_and_its_console_is() -> None:
    """Standard input from NUL says isatty() like a console; its reader tells the two apart."""
    assert not is_terminal(_stdin_over(CharacterDevice()), "win32")
    assert is_terminal(_stdin_over(_WindowsConsoleIO()), "win32")
    assert is_terminal(_stdin_over(CharacterDevice()), "linux")
    assert (is_terminal(Terminal(), "linux"), is_terminal(Terminal(), "win32")) == (True, False)


def test_the_real_null_device_is_never_a_terminal() -> None:
    """On the OS the suite runs on, a stream opened on its null device has nobody behind it."""
    with Path(os.devnull).open(encoding="utf-8") as nobody:
        assert (reader_name(nobody), is_terminal(nobody, sys.platform)) == ("FileIO", False)


def test_a_stream_without_a_raw_reader_names_none() -> None:
    """In-memory streams have no raw reader underneath, whatever wraps them."""
    streams = (io.StringIO(), io.TextIOWrapper(io.BytesIO()))
    assert [reader_name(stream) for stream in streams] == ["NoneType", "NoneType"]


def test_a_question_nobody_can_answer_is_a_no(capsys: pytest.CaptureFixture[str]) -> None:
    """Without a standard input, or with a closed one, nothing is asked and the answer is no."""
    assert [confirmed("Approve?", stream) for stream in (None, _closed())] == [False, False]
    assert capsys.readouterr().out == ""
