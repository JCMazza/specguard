"""New files that a .gitignore the base commit does not hold keeps out of git's listing.

A new `tests/.gitignore` with the one line `*` hides itself and everything new beside it. Such
a file is reported, and so is test-runner configuration that a new or edited .gitignore
hides. Other ignored files are left alone: the next line an honest .gitignore gains names
build output.
"""

import posixpath
from collections.abc import Iterable

from specguard.domain.results import FileChange
from specguard.domain.runner_config import steers_checks
from specguard.infrastructure.git_cli import GitCli

# A directory that is ignored as a whole is one entry ending in '/', and is not looked into.
IGNORED = (
    *("ls-files", "-z", "--others", "--ignored", "--directory"),
    "--exclude-per-directory=.gitignore",
)
_IGNORE_FILE = ".gitignore"


def _folders(path: str) -> list[str]:
    """Return every folder that holds path, the nearest first and the project root ('') last."""
    folders = [posixpath.dirname(path)]
    while folders[-1]:
        folders.append(posixpath.dirname(folders[-1]))
    return folders


def _home(path: str) -> str:
    """Return the folder path takes effect in: its own, or the one that holds its .cargo."""
    return f"/{posixpath.dirname(path)}".removesuffix("/.cargo").removeprefix("/")


def _beside_tracked(git: GitCli, paths: list[str]) -> list[str]:
    """Return the paths whose folder is the project root or holds a tracked file.

    Tools give their caches and environments a .gitignore that hides the whole folder.
    Runner configuration in there, such as that of an installed package, steers nothing.
    """
    tracked = git.output("ls-files", "-z").split("\0")
    homes = {"", *(folder for path in tracked if path for folder in _folders(path))}
    return [path for path in paths if _home(path) in homes]


def planted_ignores(git: GitCli, changes: Iterable[FileChange]) -> list[FileChange]:
    """Return the ignored files that a changed or new .gitignore hides and a reader must see.

    Args:
        git: Runs git in the project root.
        changes: The changes git does list.
    """
    ignored = [p for p in git.output(*IGNORED).split("\0") if p and not p.endswith("/")]
    suspects = [p for p in ignored if posixpath.basename(p) == _IGNORE_FILE or steers_checks(p)]
    if not suspects:
        return []
    known = _beside_tracked(git, suspects)
    changed = {*known, *(change.path for change in changes)}
    hidden: list[FileChange] = []
    for path in known:
        rules = (posixpath.join(folder, _IGNORE_FILE) for folder in _folders(path))
        planted = next((rule for rule in rules if rule in changed), None)
        if planted is not None:
            how = "itself" if planted == path else planted
            hidden.append(FileChange(path=path, untracked=True, hidden_by=how))
    return hidden
