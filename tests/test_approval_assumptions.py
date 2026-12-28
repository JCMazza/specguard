"""The assumptions of the spec under review: what the service finds and the panel prints."""

from datetime import UTC, datetime

from rich.console import Console

from specguard.adapters.spec_panel import LEGACY_NOTE, render_review
from specguard.domain.models import Assumption
from specguard.services.approval_service import ApprovalService, SpecReview
from specguard.services.spec_assumptions import SpecAssumptions
from tests.builders import SPEC_PATH, make_loaded
from tests.cli_helpers import PANEL_CORNERS
from tests.fake_runners import FakeChangeSet
from tests.fake_state import FakeApprovalStore
from tests.fakes import LOG_ERROR, FakeLockedFiles, FakeRepository, UnreadableLogRepository

MINE, THEIRS = (
    Assumption(spec_id=spec_id, text="UTC everywhere", logged_at=datetime(2026, 1, 1, tzinfo=UTC))
    for spec_id in ("demo", "other")
)


def _approvals(log: FakeRepository, store: FakeApprovalStore | None = None) -> ApprovalService:
    """Build the approval service over fakes, with log as its assumption log."""
    store = store or FakeApprovalStore()
    return ApprovalService(FakeRepository(), store, FakeChangeSet(), FakeLockedFiles(), log)


def test_a_review_and_a_status_carry_only_the_assumptions_of_their_spec() -> None:
    """Entries logged against another spec belong to that spec's review."""
    log = FakeRepository()
    log.logged += [THEIRS, MINE]
    service = _approvals(log)
    assert service.review(make_loaded()).logged == SpecAssumptions(entries=(MINE,))
    assert service.status(make_loaded()).assumptions == (MINE,)


def test_a_spec_can_be_reviewed_and_approved_while_the_log_cannot_be_read() -> None:
    """The review and the status say why they list nothing, and the approval is recorded."""
    store = FakeApprovalStore()
    service = _approvals(UnreadableLogRepository(), store)
    review, status = service.review(make_loaded()), service.status(make_loaded())
    service.approve(review)
    assert review.logged == SpecAssumptions(log_error=LOG_ERROR)
    assert (status.assumptions, status.assumption_log_error) == ((), LOG_ERROR)
    assert list(store.approvals) == [SPEC_PATH]


def test_the_assumptions_follow_the_panel_and_precede_the_legacy_note() -> None:
    """They are not part of what an approval covers, so they stand outside the panel."""
    review = SpecReview(
        loaded=make_loaded(),
        approved=False,
        base_is_head=True,
        legacy_approval_file=True,
        locked=(),
        logged=SpecAssumptions(entries=(MINE,)),
    )
    console = Console(record=True, width=200)
    render_review(console, review)
    lines = [line.rstrip() for line in console.export_text().splitlines()]
    assert lines[-4].startswith(PANEL_CORNERS)
    assert lines[-3:] == ["Assumptions logged (1):", "  - UTC everywhere", LEGACY_NOTE]
