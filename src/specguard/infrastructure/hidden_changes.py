"""Changes `git diff` cannot see: entries flagged skip-worktree or assume-unchanged."""

import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from specguard.domain.results import FileChange
from specguard.infrastructure.git_cli import GitCli
from specguard.infrastructure.git_objects import (
    files_matching,
    lstat_mode,
    same_commit,
    same_target,
)

SYMLINK, GITLINK = "120000", "160000"


@dataclass(frozen=True)
class FlaggedEntry:
    """An index entry whose working-tree file git assumes is unchanged.

    Attributes:
        path: Project-relative path.
        skip_worktree: True for the flag a sparse checkout puts on the files it leaves
            out; False when the entry is only marked assume-unchanged.
        mode: What git tracks at the path: 120000 is a symbolic link, 160000 a submodule
            and anything else a file.
        object_id: The blob the index holds for a file or link; a submodule's commit.
    """

    path: str
    skip_worktree: bool
    mode: str
    object_id: str


def _entry(record: str) -> FlaggedEntry:
    """Build an entry from one "tag mode object stage<TAB>path" record."""
    details, _, path = record.partition("\t")
    tag, mode, object_id, _stage = details.split(" ")
    return FlaggedEntry(path=path, skip_worktree=tag in "Ss", mode=mode, object_id=object_id)


def flagged_entries(listing: str) -> list[FlaggedEntry]:
    """Parse `git ls-files -v -s -z`: 'S' or 's' is skip-worktree, any lowercase tag flagged."""
    records = filter(None, listing.split("\0"))
    return [_entry(record) for record in records if record[0] == "S" or record[0].islower()]


# What may stand on disk for an entry besides a regular file, and how it is compared.
# Any other pairing, such as a directory or a link where a file is tracked, is a change.
_COMPARISONS: dict[tuple[int, str], Callable[[GitCli, Path, str], bool]] = {
    (stat.S_IFLNK, SYMLINK): same_target,
    (stat.S_IFDIR, GITLINK): same_commit,
}


class HiddenChanges:
    """Finds flagged entries that were edited, replaced or deleted behind git's back."""

    def __init__(self, git: GitCli, root: Path) -> None:
        """Create the finder.

        Args:
            git: Runs git in the project root.
            root: Project root, where flagged paths are looked at without starting git.
        """
        self._git = git
        self._root = root

    def find(self, known: set[str]) -> list[FileChange]:
        """Return flagged entries, other than the `known` changes, that differ on disk.

        An agent could flag a locked test and then edit or delete it invisibly. Git's
        own diff already lists every flagged entry that differs from the base commit in
        the index, so the others equal the base and are compared with what is on disk.
        Nearly all flagged files are the ones a sparse checkout leaves out, so presence
        is checked in-process: git runs once per batch of files that exist, and once
        per link or submodule.
        """
        listing = self._git.output("ls-files", "-v", "-s", "-z")
        entries = [entry for entry in flagged_entries(listing) if entry.path not in known]
        on_disk = [(entry, lstat_mode(self._root / entry.path)) for entry in entries]
        missing = [entry for entry, mode in on_disk if mode is None]
        present = [(entry, mode) for entry, mode in on_disk if mode is not None]
        changed = self._edited(present) + self._unexplained(missing)
        return [FileChange(path=entry.path) for entry in changed]

    def _edited(self, present: list[tuple[FlaggedEntry, int]]) -> list[FlaggedEntry]:
        """Return the entries whose file, link or submodule is not what the index holds."""
        # A file is compared whatever the entry's mode: where links are not supported,
        # git checks a link out as a file that holds its target, which is the link's blob.
        files = {entry.path: entry.object_id for entry, mode in present if stat.S_ISREG(mode)}
        intact = files_matching(self._git, files)
        return [e for e, mode in present if e.path not in intact and self._replaced(e, mode)]

    def _replaced(self, entry: FlaggedEntry, mode: int) -> bool:
        """Return True unless a link or submodule on disk is the one the index holds."""
        same = _COMPARISONS.get((stat.S_IFMT(mode), entry.mode))
        return same is None or not same(self._git, self._root / entry.path, entry.object_id)

    def _unexplained(self, missing: list[FlaggedEntry]) -> list[FlaggedEntry]:
        """Drop the missing files that a sparse checkout, not a deletion, accounts for."""
        if not any(entry.skip_worktree for entry in missing):
            return missing
        if self._git.probe("config", "--type=bool", "core.sparseCheckout") != "true":
            return missing
        return [entry for entry in missing if not entry.skip_worktree]
