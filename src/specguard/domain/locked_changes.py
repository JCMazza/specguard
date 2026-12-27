"""How one snapshot of locked files differs from an earlier one."""

from collections.abc import Sequence
from enum import StrEnum

from specguard.domain.base import FrozenModel
from specguard.domain.models import LockedFile


class ChangeKind(StrEnum):
    """How a path differs between two snapshots.

    The values are what a reader is shown. They hold even when the two snapshots were
    taken with different patterns: a path can then leave or enter a snapshot although
    nobody deleted or created the file.
    """

    MODIFIED = "modified"
    DROPPED = "no longer locked"
    ADDED = "newly locked"


class LockedChange(FrozenModel):
    """One path that is not the same in two snapshots.

    Attributes:
        path: Project-relative posix path.
        kind: How the later snapshot differs from the earlier one at this path.
    """

    path: str
    kind: ChangeKind


def locked_changes(
    before: Sequence[LockedFile], after: Sequence[LockedFile]
) -> tuple[LockedChange, ...]:
    """Return each path that the two snapshots do not hold with one content, sorted by path."""
    old = {file.path: file.sha256 for file in before}
    new = {file.path: file.sha256 for file in after}
    kinds = {
        **dict.fromkeys(old.keys() - new.keys(), ChangeKind.DROPPED),
        **dict.fromkeys(new.keys() - old.keys(), ChangeKind.ADDED),
        **{path: ChangeKind.MODIFIED for path in old.keys() & new.keys() if old[path] != new[path]},
    }
    return tuple(LockedChange(path=path, kind=kinds[path]) for path in sorted(kinds))
