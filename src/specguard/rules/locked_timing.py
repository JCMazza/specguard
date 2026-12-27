"""Which locked files differ from an approval, and whether the check command changed them."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from specguard.domain.locked_changes import ChangeKind, locked_changes
from specguard.domain.models import ApprovalRecord, LockedFile

_BY_THE_RUN = " (while the check command ran)"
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


def locked_differences(
    record: ApprovalRecord | None,
    before: Sequence[LockedFile],
    after: Sequence[LockedFile],
    words: Mapping[ChangeKind, str],
) -> LockedDifferences:
    """Compare both snapshots of the locked files with the one an approval recorded.

    Args:
        record: The approval; without one there is nothing to differ from.
        before: The locked files before any check command ran.
        after: The locked files now.
        words: How each kind of change is worded.
    """
    if record is None:
        return LockedDifferences()
    earlier = {change.path: change for change in locked_changes(record.locked, before)}
    left = {change.path: change for change in locked_changes(record.locked, after)}
    notes = {path: "" if path in earlier else _BY_THE_RUN for path in left}
    notes |= dict.fromkeys(earlier.keys() - left.keys(), _UNDONE)
    changes = earlier | left
    return LockedDifferences(
        findings=tuple(f"{words[changes[p].kind]}: {p}{notes[p]}" for p in sorted(changes)),
        by_the_run=set(notes.values()) == {_BY_THE_RUN},
    )
