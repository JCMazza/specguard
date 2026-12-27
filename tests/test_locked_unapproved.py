"""The locked-tests gate for a spec that is not approved: it names a change and raises no alarm."""

from specguard.domain.models import ApprovalRecord, LockedFile
from specguard.domain.results import RuleResult, RuleStatus
from specguard.rules.locked_standing import NOT_APPROVED, NOTHING_LOCKED
from specguard.rules.locked_test_rule import UNAPPROVED_DIFFERS, LockedTestRule
from tests.builders import make_ctx
from tests.fakes import FakeLockedFiles

A, B, C = "a.locked.test.py", "tests/b.locked.test.ts", "tests/c.locked.test.py"


def _pinned(**sha_by_name: str) -> tuple[LockedFile, ...]:
    """Build a snapshot from keyword pairs: a='1' pins A at hash '1' (likewise b and c)."""
    paths = {"a": A, "b": B, "c": C}
    return tuple(LockedFile(path=paths[name], sha256=sha) for name, sha in sha_by_name.items())


def test_a_spec_never_approved_fails_without_sounding_like_tampering() -> None:
    """With no approval on record the gate says what it found and why it still cannot pass."""
    locked = FakeLockedFiles(_pinned(a="1"))
    result = LockedTestRule(locked).evaluate(make_ctx(approved=False))
    found = "1 file(s) match locked_patterns; no approval has pinned them yet."
    assert (result.status, result.findings) == (RuleStatus.FAIL, ())
    assert result.message == f"{found} {NOT_APPROVED}"
    assert NOT_APPROVED == "This gate cannot pass until the spec is approved (see spec-integrity)."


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
        "Revert the change, or the user reviews it and runs `specguard approve`."
    )
    assert result.findings == (f"modified: {A}", f"no longer locked: {B}", f"newly locked: {C}")


def test_an_edited_spec_whose_locked_files_are_untouched_only_lacks_approval() -> None:
    """With nothing to name, the gate says the files were compared and none differs."""
    result = _after_a_spec_edit(_pinned(a="1"), _pinned(a="1"))
    found = "1 locked file(s) match the last approved snapshot."
    assert (result.status, result.findings) == (RuleStatus.FAIL, ())
    assert result.message == f"{found} {NOT_APPROVED}"


def test_nothing_locked_is_no_failure_whether_or_not_the_spec_was_ever_approved() -> None:
    """An unapproved spec fails spec-integrity; it does not fail a gate with nothing to guard."""
    never = LockedTestRule(FakeLockedFiles()).evaluate(make_ctx(approved=False))
    edited = _after_a_spec_edit((), ())
    assert never == edited
    assert (never.status, never.message) == (RuleStatus.PASS, NOTHING_LOCKED)
    assert NOTHING_LOCKED == "No file matches locked_patterns; nothing is locked."


def test_a_file_that_an_earlier_approval_locked_still_fails_once_nothing_is() -> None:
    """Emptying the patterns, or deleting the file, is no way out of the gate."""
    result = _after_a_spec_edit(_pinned(a="1"), ())
    assert (result.status, result.findings) == (RuleStatus.FAIL, (f"no longer locked: {A}",))
