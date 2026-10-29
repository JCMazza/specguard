"""Path normalisation shared by rules so Windows and POSIX paths compare equal."""

from pathlib import PurePosixPath

STATE_DIR = ".specguard"


def normalize(path: str) -> str:
    r"""Return a posix-style, project-relative form of path.

    Backslashes become slashes and a leading './' or surrounding whitespace is
    dropped, so 'src\\app.py', './src/app.py' and 'src/app.py' all compare equal.
    """
    return PurePosixPath(path.strip().replace("\\", "/")).as_posix()
