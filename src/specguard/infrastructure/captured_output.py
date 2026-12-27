"""Decoding of captured command output: a capped tail for people, all of it for parsers."""

import io
from typing import IO


def read_tail(stream: IO[bytes], limit: int) -> str:
    """Decode at most the last `limit` bytes of a captured stream, noting any truncation.

    Line endings are normalised to LF, as text-mode pipes did, so output reads the same
    on Windows (CRLF) as elsewhere.
    """
    size = stream.seek(0, io.SEEK_END)
    start = max(0, size - limit)
    stream.seek(start)
    text = stream.read().decode("utf-8", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return f"[... {start} earlier bytes truncated ...]\n{text}" if start else text


def read_all(stream: IO[bytes]) -> str:
    """Decode a whole captured stream as written, for output that is parsed, not shown."""
    stream.seek(0)
    return stream.read().decode("utf-8", errors="replace")
