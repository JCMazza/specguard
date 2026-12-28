"""A mark the operating system leaves on a file each time it is written or replaced."""

from pathlib import Path


def write_stamp(path: Path) -> str:
    """Return the file's identity and its modification and change times; "" if there are none.

    A program can set the modification time back but not the change time, so on Linux and
    macOS a file that was rewritten and then restored still differs here. Windows has no
    change time: there only the identity and the modification time tell.
    """
    try:
        found = path.stat()
    except (OSError, ValueError):
        return ""
    return f"{found.st_ino}:{found.st_mtime_ns}:{found.st_ctime_ns}"
