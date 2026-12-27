"""Compares a changed file with its text at the spec's base commit, for the gates that ask."""

import posixpath

from specguard.domain.ports import SourceReaderPort
from specguard.domain.results import FileChange, VerificationContext
from specguard.domain.system_ports import BaseReaderPort
from specguard.rules.anti_slop_rule import EMPTY_BY_CONVENTION
from specguard.rules.limits import MAX_READ_BYTES
from specguard.rules.slight_changes import SlightChanges
from specguard.rules.substance import COSMETIC, Extent, code_lines, extent


class BaseComparison:
    """Tells how much of a change is work, by the text rule in substance.py."""

    def __init__(self, reader: SourceReaderPort, base: BaseReaderPort) -> None:
        """Create the comparison.

        Args:
            reader: Reads files as they are now.
            base: Reads files as they were at the base commit.
        """
        self._reader = reader
        self._base = base

    def slight_changes(self, ctx: VerificationContext) -> SlightChanges:
        """Return the declared files that changed, yet not in anything that is work."""
        spec = ctx.loaded.spec
        touched = [change for change in ctx.diff if change.path in spec.touches]
        judged = [(change.path, self.extent(change, spec.base_ref)) for change in touched]
        return SlightChanges(
            layout=tuple(f"{path} ({what})" for path, what in judged if what is Extent.LAYOUT),
            cosmetic=tuple(f"{path} ({what})" for path, what in judged if what in COSMETIC),
        )

    def extent(self, change: FileChange, base_ref: str) -> Extent:
        """Tell what a change amounts to: WORK, unless its text shows that it is less.

        A deleted or binary file has no text to show it, and neither has a change of mode
        alone, which leaves the text as it was and counts no lines.
        """
        now = self._now(change)
        if now is None:
            return Extent.WORK
        before = self._before(change, base_ref)
        if before is None:
            return _extent_of_new(change.path, now)
        if now == before and not change.added:
            return Extent.WORK
        return _extent_of_edit(change.path, before, now)

    def gained_code(self, change: FileChange, base_ref: str) -> bool:
        """Return True when the file has more lines of code than at the base commit.

        A file whose text cannot be read is judged by git's line counts, and a new file had
        no code before.
        """
        now = self._now(change)
        if now is None:
            return change.added > change.deleted
        before = self._before(change, base_ref) or ""
        return len(code_lines(change.path, now)) > len(code_lines(change.path, before))

    def _now(self, change: FileChange) -> str | None:
        """Return the file's present text; None if it is gone, unreadable, too large or binary."""
        text = self._reader.read_source(change.path, MAX_READ_BYTES)
        return None if text is None or "\0" in text else text

    def _before(self, change: FileChange, base_ref: str) -> str | None:
        """Return the file's text at base_ref, or None when it has none there."""
        return None if change.untracked else self._base.read_at(base_ref, change.path)


def _extent_of_edit(path: str, before: str, now: str) -> Extent:
    """Judge an edited file: in one that is all comments, an edit to them is the work.

    Go's doc.go is such a file: a package comment above the one line that names the package.
    """
    found = extent(path, before, now)
    if found is Extent.COMMENTS and len(code_lines(path, before)) <= 1:
        return Extent.WORK
    return found


def _extent_of_new(path: str, text: str) -> Extent:
    """Judge a file with no earlier version: one that holds nothing but comments is no work.

    An empty file is the anti-slop gate's to judge, and so is a marker file.
    """
    if not text.strip() or posixpath.basename(path) in EMPTY_BY_CONVENTION:
        return Extent.WORK
    return extent(path, "", text)
