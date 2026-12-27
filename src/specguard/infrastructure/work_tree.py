"""Which git work tree a directory belongs to, and whether git looks at that one."""

import os
from pathlib import Path

from specguard.domain.exceptions import CommandExecutionError
from specguard.infrastructure.git_cli import GitCli


def enclosing_work_tree(directory: Path) -> Path | None:
    """Return the nearest of directory and its parents that holds a `.git`, or None.

    `.git` is a file in a linked worktree and in a submodule. No git command is run, so
    the answer does not depend on git being installed or trusting the directory's owner.
    lexists also answers for a parent this user may not search, where Path.exists raises.
    """
    candidates = (directory, *directory.parents)
    return next((top for top in candidates if os.path.lexists(top / ".git")), None)


def _same_directory(one: Path, other: Path) -> bool:
    """Return True if both paths name one existing directory, however each is spelled."""
    try:
        return one.samefile(other)
    except OSError:
        return False


def require_project_work_tree(git: GitCli, root: Path) -> None:
    """Fail closed unless git's work tree is the repository directory that holds root.

    `core.worktree` and GIT_WORK_TREE point git at another directory. Its diff and file
    listings would then describe that directory, while rules read files and invariant
    commands run in the project root.

    Raises:
        CommandExecutionError: The work tree is redirected, or git has none.
    """
    answer = git.output("rev-parse", "--is-inside-work-tree", "--show-cdup", "--show-toplevel")
    inside, way_up, reported = [*answer.splitlines(), "", "", ""][:3]
    top = enclosing_work_tree(root)
    # The way up from root is a run of `../`, so the decision never rests on the path git
    # prints. That path is decoded, and a directory name that is not UTF-8 does not
    # survive decoding; it only serves the message.
    if inside == "true" and top is not None and _same_directory(root / way_up, top):
        return
    msg = (
        f"git's work tree is '{reported}', not the repository that holds '{root}'. "
        "Unset core.worktree (git config --unset core.worktree) and GIT_WORK_TREE."
    )
    raise CommandExecutionError(msg)
