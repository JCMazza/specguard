"""Which locked files differ from an approval, and whether the check command changed them."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from specguard.domain.locked_changes import ChangeKind, locked_changes
from specguard.domain.models import ApprovalRecord, LockedFile

_BY_THE_RUN = " (while the check command ran)"
_SWAPPED = " (while the check command ran, which then put it back)"
_UNDONE = " (before the check command ran, which put it back)"


@dataclass(frozen=True)
class LockedDifferences:
    """How the locked files differ from the ones an approval pinned.

    Attributes:
        findings: One entry per path: what happened to it, and what part the check command
            had in it.
        by_the_run: Whether all of it happened while the check command ran.
    """

    findings: tuple[str, ...] = ()
    by_the_run: bool = False


def _swapped(before: Sequence[LockedFile], after: Sequence[LockedFile]) -> set[str]:
    """Return the paths that hold what they held before the run but were written during it."""
    old = {file.path: file for file in before}
    pairs = ((old[file.path], file) for file in after if file.path in old)
    return {new.path for was, new in pairs if was.sha256 == new.sha256 and was.stamp != new.stamp}


def locked_differences(
    record: ApprovalRecord | None,
    before: Sequence[LockedFile],
    after: Sequence[LockedFile],
    words: Mapping[ChangeKind, str],
) -> LockedDifferences:
    """Compare the locked files before and after the check commands with an approval's.

    Without a record there is nothing to differ from. words holds the word for each kind.
    """
    if record is None:
        return LockedDifferences()
    earlier = {change.path: change for change in locked_changes(record.locked, before)}
    left = {change.path: change for change in locked_changes(record.locked, after)}
    notes = {path: "" if path in earlier else _BY_THE_RUN for path in left}
    notes |= dict.fromkeys(earlier.keys() - left.keys(), _UNDONE)
    kinds = {path: words[change.kind] for path, change in (earlier | left).items()}
    swapped = _swapped(before, after) - kinds.keys()
    notes |= dict.fromkeys(swapped, _SWAPPED)
    kinds |= dict.fromkeys(swapped, words[ChangeKind.MODIFIED])
    return LockedDifferences(
        findings=tuple(f"{kinds[path]}: {path}{notes[path]}" for path in sorted(kinds)),
        by_the_run=bool(notes) and set(notes.values()) <= {_BY_THE_RUN, _SWAPPED},
    )
