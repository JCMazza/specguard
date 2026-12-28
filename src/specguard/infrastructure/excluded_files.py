"""Untracked files that only the repository's private settings keep out of git's listing.

`git ls-files --others --exclude-standard` obeys .git/info/exclude and a core.excludesFile
set in .git/config. An agent can write to both and nobody sees them in a diff, so a file
they hide is reported. The project's .gitignore files and the user's own excludes stand.
"""

import os
from pathlib import Path

from specguard.domain.results import FileChange
from specguard.infrastructure.git_cli import GitCli
from specguard.infrastructure.git_filters import REPOSITORY_SCOPES

EXCLUDES = ("config", "--show-scope", "-z", "--type=path", "--get-all", "core.excludesFile")
NEW_FILES = ("ls-files", "-z", "--others", "--exclude-per-directory=.gitignore")
_INFO = ".git/info/exclude"
_EITHER = f"{_INFO} or core.excludesFile in .git/config"


def _default_excludes() -> Path:
    """Return the file git reads the user's excludes from when no configuration names one."""
    configured = os.environ.get("XDG_CONFIG_HOME")
    return (Path(configured) if configured else Path.home() / ".config") / "git" / "ignore"


def excluded_files(git: GitCli, root: Path, visible: set[str]) -> list[FileChange]:
    """Return the untracked files missing from visible that no accepted rule ignores.

    Args:
        git: Runs git in the project root.
        root: Absolute project root.
        visible: The untracked files git lists when it obeys every exclude.
    """
    fields = (git.probe(*EXCLUDES) or "").split("\0")
    settings = list(zip(fields[0::2], fields[1::2], strict=False))
    trusted = [path for scope, path in settings if scope not in REPOSITORY_SCOPES]
    file = root / trusted[-1] if trusted else _default_excludes()
    options = [f"--exclude-from={file}"] if file.is_file() else []
    listed = set(git.output(*NEW_FILES, *options).split("\0")) - visible - {""}
    how = _INFO if len(trusted) == len(settings) else _EITHER
    return [FileChange(path=path, untracked=True, hidden_by=how) for path in sorted(listed)]
