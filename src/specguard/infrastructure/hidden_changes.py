"""Changes `git diff` cannot see: files flagged skip-worktree or assume-unchanged."""

from dataclasses import dataclass
from pathlib import Path

from specguard.domain.results import FileChange
from specguard.infrastructure.git_cli import GitCli


@dataclass(frozen=True)
class FlaggedEntry:
    """An index entry whose working-tree file git assumes is unchanged.

    Attributes:
        path: Project-relative path.
        skip_worktree: True for the flag a sparse checkout puts on the files it leaves
            out; False when the entry is only marked assume-unchanged.
    """

    path: str
    skip_worktree: bool


def flagged_entries(listing: str) -> list[FlaggedEntry]:
    """Parse `git ls-files -v -z`: 'S' or 's' is skip-worktree, any lowercase tag flagged."""
    records = filter(None, listing.split("\0"))
    return [
        FlaggedEntry(path=record[2:], skip_worktree=record[0] in "Ss")
        for record in records
        if record[0] == "S" or record[0].islower()
    ]


class HiddenChanges:
    """Finds flagged files that were edited, replaced or deleted behind git's back."""

    def __init__(self, git: GitCli, root: Path) -> None:
        """Create the finder.

        Args:
            git: Runs git in the project root.
            root: Project root, where flagged files are looked for without starting git.
        """
        self._git = git
        self._root = root

    def find(self, base_ref: str, known: set[str]) -> list[FileChange]:
        """Return flagged files, other than the `known` changes, that differ from base_ref.

        An agent could flag a locked test and then edit or delete it invisibly. Git's
        own diff already lists every flagged file whose index entry differs from
        base_ref, so the others are in the base commit and a missing one was deleted.
        Nearly all flagged files are the ones a sparse checkout leaves out, so presence
        is checked in-process and git runs only for flagged files that exist.
        """
        flagged = flagged_entries(self._git.output("ls-files", "-v", "-z"))
        entries = [entry for entry in flagged if entry.path not in known]
        missing = [entry for entry in entries if not self._on_disk(entry.path)]
        gone = {entry.path for entry in missing}
        present = [entry.path for entry in entries if entry.path not in gone]
        changed = [path for path in present if self._edited(base_ref, path)]
        changed += [entry.path for entry in self._unexplained(missing)]
        return [FileChange(path=path) for path in changed]

    def _on_disk(self, path: str) -> bool:
        """Return True if anything, even a dangling symlink, exists at path."""
        return (self._root / path).exists(follow_symlinks=False)

    def _edited(self, base_ref: str, path: str) -> bool:
        """Return True unless the file on disk hashes to the blob base_ref has for it."""
        current = self._git.run("hash-object", "--", path)
        if not current.ok:
            # A directory or an unreadable file in the tracked file's place cannot be
            # shown to be unchanged, so it counts as a change.
            return True
        blob = self._git.probe("rev-parse", "--verify", "--quiet", f"{base_ref}:./{path}")
        return current.stdout.strip() != blob

    def _unexplained(self, missing: list[FlaggedEntry]) -> list[FlaggedEntry]:
        """Drop the missing files that a sparse checkout, not a deletion, accounts for."""
        if not any(entry.skip_worktree for entry in missing):
            return missing
        if self._git.probe("config", "--type=bool", "core.sparseCheckout") != "true":
            return missing
        return [entry for entry in missing if not entry.skip_worktree]
