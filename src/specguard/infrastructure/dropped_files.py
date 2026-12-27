"""Files the index no longer lists (`git rm --cached`) although they are still on disk."""

import stat
from dataclasses import dataclass
from pathlib import Path

from specguard.infrastructure.git_cli import BUILT_IN_DIFF, GitCli
from specguard.infrastructure.git_objects import files_matching, lstat_mode

# One header per changed path, carrying its mode and full blob id at the base commit.
RAW = ("diff", *BUILT_IN_DIFF, "--raw", "-z", "--no-renames", "--relative", "--no-abbrev")
_FILE, _EXECUTABLE = "100644", "100755"


@dataclass(frozen=True)
class BaseEntry:
    """What the base commit holds at a path that changed since.

    Attributes:
        path: Project-relative path.
        mode: Git's mode for the path at the base, such as 100644; 000000 if it is new.
        object_id: The blob the base holds for the path.
    """

    path: str
    mode: str
    object_id: str


def base_entries(raw: str) -> list[BaseEntry]:
    """Parse `git diff --raw -z --no-renames --no-abbrev`: a header, then its path."""
    fields = raw.split("\0")
    records = zip(fields[0::2], fields[1::2], strict=False)
    headers = ((header.split(" "), path) for header, path in records)
    return [BaseEntry(path=path, mode=h[0][1:], object_id=h[2]) for h, path in headers]


def possibly_changed(git: GitCli, root: Path, base_ref: str, dropped: set[str]) -> list[str]:
    """Return, sorted, the dropped paths whose file is not surely the one base_ref holds.

    A regular file with the base's mode and content is unchanged. Those are recognised
    with one diff and one hash per batch of files, so a directory of thousands dropped
    from the index does not cost a git process per file. Git measures the rest.
    """
    if not dropped:
        return []
    entries = base_entries(git.output(*RAW, base_ref, "--"))
    kept = [entry for entry in entries if entry.path in dropped and _kept_mode(root, entry)]
    unchanged = files_matching(git, {entry.path: entry.object_id for entry in kept})
    return sorted(dropped - unchanged)


def _kept_mode(root: Path, entry: BaseEntry) -> bool:
    """Return True if a regular file with the base's executable bit is at the entry's path."""
    mode = lstat_mode(root / entry.path)
    if mode is None or not stat.S_ISREG(mode):
        return False
    return entry.mode == (_EXECUTABLE if mode & stat.S_IXUSR else _FILE)
