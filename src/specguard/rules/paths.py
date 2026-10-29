"""Path helpers shared by rules so Windows and POSIX paths compare equal."""

from pathlib import PurePosixPath

from specguard.domain.conventions import is_state


def normalize(path: str) -> str:
    r"""Return a posix-style, project-relative form of path.

    Backslashes become slashes and a leading './' or surrounding whitespace is
    dropped, so 'src\\app.py', './src/app.py' and 'src/app.py' all compare equal.
    """
    return PurePosixPath(path.strip().replace("\\", "/")).as_posix()


def is_bookkeeping(path: str, spec_path: str) -> bool:
    """Return True for the spec file itself and specguard's own state files.

    Editing these is part of the workflow, so they never count as scope creep
    or against a diff budget.
    """
    normalized = normalize(path)
    return normalized == normalize(spec_path) or is_state(normalized)
