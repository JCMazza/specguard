"""Which git work tree a directory belongs to, read from the directories above it."""

import os
from pathlib import Path


def enclosing_work_tree(directory: Path) -> Path | None:
    """Return the nearest of directory and its parents that holds a `.git`, or None.

    `.git` is a file in a linked worktree and in a submodule. No git command is run, so
    the answer does not depend on git being installed or trusting the directory's owner.
    lexists also answers for a parent this user may not search, where Path.exists raises.
    """
    candidates = (directory, *directory.parents)
    return next((top for top in candidates if os.path.lexists(top / ".git")), None)
