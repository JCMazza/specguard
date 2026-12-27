"""Executable lookup that never trusts the working directory or relative PATH entries."""

import os
from collections.abc import Mapping
from pathlib import Path, PurePath, PureWindowsPath

# What cmd.exe and shutil.which assume when PATHEXT names no suffix.
DEFAULT_PATHEXT = ".COM;.EXE;.BAT;.CMD"


def _suffixes(pathext: str) -> list[str]:
    """Split a PATHEXT value, which is ';'-separated on every platform."""
    return [suffix for suffix in pathext.split(";") if suffix]


def _candidate_names(name: str, pathext: str | None) -> list[str]:
    """Names to try: as-is on POSIX; with each PATHEXT suffix on Windows unless present."""
    if pathext is None:
        return [name]
    suffixes = _suffixes(pathext) or _suffixes(DEFAULT_PATHEXT)
    if Path(name).suffix.lower() in {suffix.lower() for suffix in suffixes}:
        return [name]
    return [name + suffix for suffix in suffixes]


def find_executable(name: str, path_env: str, pathext: str | None) -> str | None:
    """Return the first executable called name on an absolute PATH entry, or None.

    Unlike shutil.which on Windows, the current directory and relative PATH entries are
    never searched, so a `git.bat` planted in an untrusted repository cannot hijack calls.

    Args:
        name: Bare program name (no directory part).
        path_env: The PATH value, separated by os.pathsep.
        pathext: Windows PATHEXT (e.g. ".COM;.EXE;.BAT"), or None on POSIX. A value that
            names no suffix stands for DEFAULT_PATHEXT.
    """
    names = _candidate_names(name, pathext)
    for directory in path_env.split(os.pathsep):
        if not directory or not Path(directory).is_absolute():
            continue
        for candidate in (Path(directory, n) for n in names):
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    return None


def resolve_program(program: str, root: PurePath, environ: Mapping[str, str]) -> str | None:
    """Return the file to execute for a command's program, or None if PATH has none.

    The rules are those of root's platform, so Windows behaviour can be checked anywhere.

    Args:
        program: The first word of the command.
        root: Absolute directory the command runs in. A Windows path selects PATHEXT
            lookup and the backslash as a separator.
        environ: Where PATH and PATHEXT are read from.
    """
    if root.with_segments(program).name != program:
        # Joined here because Windows looks a relative program up from the directory of
        # the calling process, not from the one the command starts in.
        return str(root / program)
    pathext = environ.get("PATHEXT", "") if isinstance(root, PureWindowsPath) else None
    return find_executable(program, environ.get("PATH", ""), pathext)
