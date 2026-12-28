"""The locked-tests gate compares two snapshots: before the check command ran, and after it."""

import pytest

from specguard.domain.models import LockedFile
from specguard.domain.results import RuleResult, RuleStatus
from specguard.rules.locked_test_rule import (
    CHANGED_BY_THE_RUN,
    DIFFERS,
    UNAPPROVED_DIFFERS,
    LockedTestRule,
)
from tests.builders import make_ctx
from tests.fakes import FakeLockedFiles

Snapshot = tuple[LockedFile, ...]
RAN = "(while the check command ran)"
UNDONE = "(before the check command ran, which put it back)"


def _snapshot(**digests: str) -> Snapshot:
    """Build a snapshot from keyword pairs: a='1' holds the file 'a' with digest '1'."""
    return tuple(LockedFile(path=path, sha256=digest) for path, digest in digests.items())


def _evaluate(before: Snapshot, after: Snapshot) -> RuleResult:
    """Run the gate for an approval that pinned a='1' and b='1'."""
    ctx = make_ctx(locked=_snapshot(a="1", b="1")).model_copy(update={"locked_before": before})
    return LockedTestRule(FakeLockedFiles(after)).evaluate(ctx)


@pytest.mark.parametrize(
    ("before", "after", "message", "findings"),
    [
        (
            _snapshot(a="1", b="1"),
            _snapshot(a="2", c="1"),
            CHANGED_BY_THE_RUN,
            (f"modified: a {RAN}", f"deleted: b {RAN}", f"added after approval: c {RAN}"),
        ),
        (_snapshot(a="2", b="1"), _snapshot(a="1", b="1"), DIFFERS, (f"modified: a {UNDONE}",)),
        (
            _snapshot(a="2", b="1"),
            _snapshot(a="3", b="2"),
            DIFFERS,
            ("modified: a", f"modified: b {RAN}"),
        ),
    ],
    ids=["by the run", "undone by the run", "both"],
)
def test_a_difference_in_either_snapshot_fails_and_says_when_it_appeared(
    before: Snapshot, after: Snapshot, message: str, findings: tuple[str, ...]
) -> None:
    """A file the command weakens, or repairs, is no longer hidden by when it is looked at."""
    result = _evaluate(before, after)
    assert (result.status, result.message) == (RuleStatus.FAIL, message)
    assert result.findings == findings


def test_a_file_swapped_during_the_run_fails_although_its_bytes_are_back() -> None:
    """The tests that ran were not the approved ones, whatever the file holds afterwards."""
    before = (LockedFile(path="a", sha256="1", stamp="t0"), LockedFile(path="b", sha256="1"))
    after = (LockedFile(path="a", sha256="1", stamp="t1"), LockedFile(path="b", sha256="1"))
    result = _evaluate(before, after)
    assert (result.status, result.message) == (RuleStatus.FAIL, CHANGED_BY_THE_RUN)
    assert result.findings == ("modified: a (while the check command ran, which then put it back)",)


def test_the_message_for_a_change_by_the_run_says_what_to_remove() -> None:
    """Reverting the file alone would not help: the next run would change it again."""
    assert CHANGED_BY_THE_RUN == (
        "The check command changed locked tests while it ran. Remove the code that does it, "
        "then restore the files."
    )


def test_a_run_that_also_edits_the_spec_does_not_hide_the_change() -> None:
    """The spec it leaves is unapproved, and is compared with what was approved before."""
    pinned = make_ctx(locked=_snapshot(a="1")).approval
    ctx = make_ctx(approved=False).model_copy(
        update={"earlier_approval": pinned, "locked_before": _snapshot(a="1")}
    )
    result = LockedTestRule(FakeLockedFiles()).evaluate(ctx)
    assert (result.status, result.message) == (RuleStatus.FAIL, UNAPPROVED_DIFFERS)
    assert result.findings == (f"no longer locked: a {RAN}",)
