"""How captured command output is decoded: a capped tail for humans, everything for parsers."""

import sys
from pathlib import Path

import pytest

from specguard.infrastructure.captured_output import read_all, read_tail
from specguard.infrastructure.subprocess_runner import SubprocessRunner


def test_output_is_capped_to_the_last_bytes(tmp_path: Path) -> None:
    """Huge output keeps only its tail (bounded memory), with a truncation note."""
    code = "import sys; sys.stdout.write('x' * 5000 + 'END')"
    result = SubprocessRunner(tmp_path, max_output_bytes=100).run(
        [sys.executable, "-c", code], timeout_s=10
    )
    assert result.stdout.startswith("[... 4903 earlier bytes truncated ...]\n")
    assert result.stdout.endswith("xEND")


def test_uncapped_output_is_returned_whole_and_unaltered(tmp_path: Path) -> None:
    """Without a cap, 1.5 MB arrives intact on both streams: no marker, no newline rewriting."""
    code = (
        "import sys; data = b'a\\rb\\r\\n' + b'x' * 1_500_000 + b'END'; "
        "sys.stdout.buffer.write(data); sys.stderr.buffer.write(data)"
    )
    result = SubprocessRunner(tmp_path, max_output_bytes=None).run(
        [sys.executable, "-c", code], timeout_s=30
    )
    assert result.stdout == "a\rb\r\n" + "x" * 1_500_000 + "END"
    assert result.stderr == result.stdout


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


@pytest.mark.parametrize(
    ("raw", "text"),
    [(b"", ""), (b"a\r\nb\rc\0d", "a\r\nb\rc\0d"), (b"caf\xc3\xa9\xff", "caf\u00e9\ufffd")],
)
def test_read_all(tmp_path: Path, raw: bytes, text: str) -> None:
    """The whole stream decodes as UTF-8 with replacement; every other byte is kept as written."""
    with (tmp_path / "stream").open("w+b") as stream:
        stream.write(raw)
        assert read_all(stream) == text
