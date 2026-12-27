"""Whether a person can be typing into a stream, answered the same way on every OS."""

from typing import IO

# The raw reader CPython puts under standard input on Windows when, and only when, the
# handle is a console's (GetConsoleMode succeeds on it).
WINDOWS_CONSOLE_READER = "_WindowsConsoleIO"


def console_input(platform: str, isatty: bool, reader: str) -> bool:
    """Return True when a stream with these traits is a console a person can type at.

    On Windows isatty() is true for every character device, the NUL device that agent
    harnesses hand a command as its standard input included, so there the stream must
    also be read through the console. A Python started with PYTHONLEGACYWINDOWSSTDIO
    never uses that reader and so never counts as a console: the safe side of a doubt.

    Args:
        platform: The machine's sys.platform.
        isatty: What the stream's isatty() answered.
        reader: Class name of the raw reader under the stream, as reader_name gives it.
    """
    return isatty and (platform != "win32" or reader == WINDOWS_CONSOLE_READER)


def reader_name(stream: IO[str]) -> str:
    """Name the class of the raw reader under a text stream ("NoneType" when it has none)."""
    buffer: object = getattr(stream, "buffer", None)
    raw: object = getattr(buffer, "raw", None)
    return type(raw).__name__


def is_terminal(stream: IO[str] | None, platform: str) -> bool:
    """Return True when stream is an open interactive terminal on this platform.

    A process started without standard input has None there, and a closed stream
    raises when asked; in both cases nobody is at the other end.
    """
    try:
        return stream is not None and console_input(platform, stream.isatty(), reader_name(stream))
    except ValueError:
        return False
