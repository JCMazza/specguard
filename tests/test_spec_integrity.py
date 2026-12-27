"""The spec-integrity gate says which way a spec is unapproved, and the way out of each."""

import pytest

from specguard.domain.models import ApprovalRecord, Mode
from specguard.domain.results import RuleResult, RuleStatus
from specguard.rules.spec_integrity_rule import (
    EDITED,
    NEVER_APPROVED,
    REVOKED,
    REVOKED_AND_EDITED,
    SpecIntegrityRule,
)
from tests.builders import FINGERPRINT, SPEC_PATH, make_ctx

OTHER_TEXT = ApprovalRecord(fingerprint="the-text-before-the-edit")
WITHDRAWN = ApprovalRecord(fingerprint=FINGERPRINT, revoked=True)
WITHDRAWN_AND_EDITED = OTHER_TEXT.model_copy(update={"revoked": True})


def _unapproved(earlier: ApprovalRecord | None, mode: Mode = Mode.IMPLEMENTATION) -> RuleResult:
    """Run the gate for a spec no approval covers, with what the store holds for its path."""
    ctx = make_ctx(mode=mode, approved=False).model_copy(update={"earlier_approval": earlier})
    return SpecIntegrityRule().evaluate(ctx)


def test_an_approved_spec_passes() -> None:
    """The text a person approved is the text being checked."""
    result = SpecIntegrityRule().evaluate(make_ctx())
    assert (result.status, result.findings) == (RuleStatus.PASS, ())
    assert result.message == "Spec matches the version a human approved."


@pytest.mark.parametrize(
    ("earlier", "message"),
    [
        (None, NEVER_APPROVED),
        (OTHER_TEXT, EDITED),
        (WITHDRAWN, REVOKED),
        (WITHDRAWN_AND_EDITED, REVOKED_AND_EDITED),
    ],
    ids=["never approved", "edited", "withdrawn", "withdrawn and edited"],
)
def test_each_way_to_be_unapproved_has_its_own_message(
    earlier: ApprovalRecord | None, message: str
) -> None:
    """Implementation fails and authoring warns, with one message and the spec's path."""
    failed, warned = _unapproved(earlier), _unapproved(earlier, Mode.AUTHORING)
    assert (failed.status, warned.status) == (RuleStatus.FAIL, RuleStatus.WARN)
    assert (failed.message, warned.message) == (message, message)
    assert failed.findings == (SPEC_PATH,)


def test_an_edited_spec_is_told_both_ways_out_and_restoring_comes_first() -> None:
    """A contract changed behind the user's back is not only told to get approved."""
    assert EDITED == (
        "Spec is not approved: its text differs from the text the user approved. "
        "Restore the approved text, or the user reviews the change and runs `specguard approve`."
    )


def test_a_withdrawn_approval_of_the_same_text_has_nothing_to_restore() -> None:
    """The text is the one the user approved, so only a new approval is missing."""
    assert REVOKED == (
        "Spec is not approved: its approval was withdrawn when the spec was created again or "
        "activated without a terminal. The user reviews it, then runs `specguard approve`."
    )


def test_withdrawing_an_approval_does_not_hide_an_edit_of_the_text() -> None:
    """An agent that edits the spec and activates it headless is still reported as an edit."""
    assert REVOKED_AND_EDITED == (
        "Spec is not approved: its text differs from the text the user last approved, and that "
        "approval was withdrawn. Restore that text, or the user reviews the change; either way "
        "the user then runs `specguard approve`."
    )


def test_a_spec_never_approved_is_told_who_approves() -> None:
    """With nothing on record there is nothing to restore: the user reviews and approves."""
    assert NEVER_APPROVED == (
        "Spec is not approved: no approval of it is on record. "
        "The user reviews it, then runs `specguard approve`."
    )
