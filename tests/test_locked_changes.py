"""locked_changes: how one snapshot of locked files differs from an earlier one."""

from specguard.domain.locked_changes import ChangeKind, LockedChange, locked_changes
from specguard.domain.models import LockedFile


def _snapshot(**sha_by_path: str) -> tuple[LockedFile, ...]:
    """Build a snapshot from keyword pairs: a='1' pins the path 'a' at hash '1'."""
    return tuple(LockedFile(path=path, sha256=sha) for path, sha in sha_by_path.items())


def test_equal_snapshots_have_no_changes_whatever_their_order() -> None:
    """The same paths with the same content are no difference; nor are two empty snapshots."""
    assert locked_changes(_snapshot(a="1", b="2"), _snapshot(b="2", a="1")) == ()
    assert locked_changes((), ()) == ()


def test_each_change_is_classified_and_sorted_by_path() -> None:
    """A path in both with other content, in the earlier only, or in the later only."""
    changes = locked_changes(_snapshot(c="3", b="2", a="1"), _snapshot(d="4", a="1", b="edited"))
    assert changes == (
        LockedChange(path="b", kind=ChangeKind.MODIFIED),
        LockedChange(path="c", kind=ChangeKind.DROPPED),
        LockedChange(path="d", kind=ChangeKind.ADDED),
    )


def test_a_kind_reads_as_what_is_true_even_when_the_patterns_changed() -> None:
    """A path can leave or enter a snapshot untouched, so the words do not say deleted or added."""
    assert [str(kind) for kind in ChangeKind] == ["modified", "no longer locked", "newly locked"]
