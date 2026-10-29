"""Executable lookup that never trusts the working directory or relative PATH entries."""

import os
from pathlib import Path


def _candidate_names(name: str, pathext: str | None) -> list[str]:
    """Names to try: as-is on POSIX; with each PATHEXT suffix on Windows unless present."""
    if pathext is None:
        return [name]
    # PATHEXT is always ';'-separated, whatever the platform.
    suffixes = [suffix for suffix in pathext.split(";") if suffix]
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
        pathext: Windows PATHEXT (e.g. ".COM;.EXE;.BAT"), or None on POSIX.
    """
    names = _candidate_names(name, pathext)
    for directory in path_env.split(os.pathsep):
        if not directory or not Path(directory).is_absolute():
            continue
        for candidate in (Path(directory, n) for n in names):
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    return None


def resolve_program(program: str) -> str | None:
    """Resolve a bare program name on PATH; a path with a directory part is used as given."""
    if Path(program).name != program:
        return program
    pathext = os.environ.get("PATHEXT") if os.name == "nt" else None
    return find_executable(program, os.environ.get("PATH", ""), pathext)
