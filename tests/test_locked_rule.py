"""The locked-tests gate: the locked files must be exactly the ones a human approved."""

from specguard.domain.models import ApprovalRecord, LockedFile, Mode
from specguard.domain.policy import Policy
from specguard.domain.results import RuleResult, RuleStatus
from specguard.rules.locked_test_rule import (
    DIFFERS,
    NO_SNAPSHOT,
    UNAPPROVED_DIFFERS,
    LockedTestRule,
)
from tests.builders import make_ctx, make_spec
from tests.fakes import FakeLockedFiles

A, B, C = "a.locked.test.py", "tests/b.locked.test.ts", "tests/c.locked.test.py"


def _pinned(**sha_by_name: str) -> tuple[LockedFile, ...]:
    """Build a snapshot from keyword pairs: a='1' pins A at hash '1' (likewise b and c)."""
    paths = {"a": A, "b": B, "c": C}
    return tuple(LockedFile(path=paths[name], sha256=sha) for name, sha in sha_by_name.items())


def _evaluate(
    approved: tuple[LockedFile, ...], current: tuple[LockedFile, ...], mode: Mode
) -> RuleResult:
    """Run the gate for a spec approved with one snapshot while the project shows another."""
    return LockedTestRule(FakeLockedFiles(current)).evaluate(make_ctx(mode=mode, locked=approved))


def test_unchanged_locked_files_pass_with_their_count() -> None:
    """The same paths with the same content pass, and the message says how many are locked."""
    result = _evaluate(_pinned(a="1", b="2"), _pinned(b="2", a="1"), Mode.IMPLEMENTATION)
    assert (result.rule_id, result.status, result.findings) == ("locked-tests", "pass", ())
    assert result.message == "2 locked file(s) match the approved snapshot."


def test_an_empty_snapshot_passes_saying_that_nothing_is_locked() -> None:
    """With nothing locked the gate must not sound like protection."""
    result = _evaluate((), (), Mode.IMPLEMENTATION)
    assert (result.status, result.message) == (
        RuleStatus.PASS,
        "No file matches locked_patterns; nothing is locked.",
    )


def test_each_difference_is_named_by_kind_and_sorted_by_path() -> None:
    """A modified, a deleted and an added file are each listed, whatever order they come in."""
    approved, current = _pinned(b="2", a="1"), _pinned(c="3", a="edited")
    result = _evaluate(approved, current, Mode.IMPLEMENTATION)
    assert (result.status, result.message) == (RuleStatus.FAIL, DIFFERS)
    assert DIFFERS == (
        "Locked tests differ from the approved snapshot. If the change is intended, the user "
        "runs `specguard approve` again."
    )
    assert result.findings == (f"modified: {A}", f"deleted: {B}", f"added after approval: {C}")


def test_an_unapproved_spec_fails_without_looking_at_any_file() -> None:
    """No approval means no snapshot: the gate fails and says who must act."""
    locked = FakeLockedFiles(_pinned(a="1"))
    result = LockedTestRule(locked).evaluate(make_ctx(approved=False))
    assert (result.status, result.message, result.findings) == (RuleStatus.FAIL, NO_SNAPSHOT, ())
    assert NO_SNAPSHOT == (
        "No approved snapshot of locked tests: the spec is not approved. "
        "The user runs `specguard approve`."
    )
    assert locked.asked == []


def _after_a_spec_edit(
    earlier: tuple[LockedFile, ...], current: tuple[LockedFile, ...]
) -> RuleResult:
    """Run the gate for a spec whose text changed after an approval that pinned earlier."""
    record = ApprovalRecord(fingerprint="the-text-before-the-edit", locked=earlier)
    ctx = make_ctx(approved=False).model_copy(update={"earlier_approval": record})
    return LockedTestRule(FakeLockedFiles(current)).evaluate(ctx)


def test_editing_the_spec_does_not_hide_a_change_to_a_locked_file() -> None:
    """Unapproved, the gate still names what differs from the last approval's snapshot."""
    result = _after_a_spec_edit(_pinned(b="2", a="1"), _pinned(c="3", a="edited"))
    assert (result.status, result.message) == (RuleStatus.FAIL, UNAPPROVED_DIFFERS)
    assert UNAPPROVED_DIFFERS == (
        "The spec is not approved, and locked tests differ from its last approved snapshot. "
        "The user reviews them, then runs `specguard approve`."
    )
    assert result.findings == (f"modified: {A}", f"no longer locked: {B}", f"newly locked: {C}")


def test_an_edited_spec_whose_locked_files_are_untouched_only_lacks_approval() -> None:
    """With nothing to name, the message is the plain one for an unapproved spec."""
    result = _after_a_spec_edit(_pinned(a="1"), _pinned(a="1"))
    assert (result.status, result.message, result.findings) == (RuleStatus.FAIL, NO_SNAPSHOT, ())


def test_authoring_mode_passes_whatever_changed() -> None:
    """Humans may edit locked tests while authoring, approved or not."""
    changed = _evaluate(_pinned(a="1"), _pinned(a="edited"), Mode.AUTHORING)
    unapproved = LockedTestRule(FakeLockedFiles()).evaluate(
        make_ctx(mode=Mode.AUTHORING, approved=False)
    )
    assert [changed.status, unapproved.status] == [RuleStatus.PASS, RuleStatus.PASS]
    assert changed.message == "Authoring mode: locked tests editable."


def test_the_snapshot_is_taken_with_the_patterns_of_the_spec() -> None:
    """The files compared are chosen by the approved spec's own policy."""
    locked = FakeLockedFiles()
    patterns = ("conftest.py", "tests/acceptance/*")
    spec = make_spec().model_copy(update={"policy": Policy(locked_patterns=patterns)})
    LockedTestRule(locked).evaluate(make_ctx(spec))
    assert locked.asked == [patterns]
