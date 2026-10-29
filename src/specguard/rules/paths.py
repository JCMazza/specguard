"""Path normalisation shared by rules so Windows and POSIX paths compare equal."""

from pathlib import PurePosixPath

STATE_DIR = ".specguard"


def normalize(path: str) -> str:
    """Return a posix-style, project-relative form of path."""
    return PurePosixPath(path.strip().replace("\\", "/")).as_posix()
