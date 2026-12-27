"""A spec's assumptions as a side note: read for its scorecard, never a reason to fail."""

from datetime import UTC, datetime, timedelta

import pytest

from specguard.domain.models import Assumption, Mode
from specguard.domain.results import RuleStatus
from specguard.services.spec_assumptions import SpecAssumptions, assumptions_of
from specguard.services.verifier_service import VerifierService
from tests.builders import SPEC_PATH, make_loaded
from tests.fake_rules import StaticRule, gate_set
from tests.fake_runners import FakeChangeSet
from tests.fake_state import FakeApprovalStore
from tests.fakes import LOG_ERROR, FakeRepository, UnreadableLogRepository

NOON = datetime(2026, 1, 1, 12, tzinfo=UTC)


def _logged(spec_id: str, text: str, hours: int = 0) -> Assumption:
    """Build an assumption logged `hours` after NOON."""
    return Assumption(spec_id=spec_id, text=text, logged_at=NOON + timedelta(hours=hours))


def _verifier(repo: FakeRepository, status: RuleStatus = RuleStatus.PASS) -> VerifierService:
    """Build a verifier with one gate of a fixed status, over repo and its demo spec."""
    store = FakeApprovalStore(active=SPEC_PATH)
    return VerifierService(repo, store, FakeChangeSet(), gate_set(StaticRule("gate", status)))


def test_only_the_spec_s_own_assumptions_are_returned_oldest_first() -> None:
    """Entries of other specs are left out, and file order gives way to the timestamps."""
    repo = FakeRepository()
    late, early = _logged("demo", "late", 2), _logged("demo", "early")
    repo.logged += [late, _logged("other", "not mine", 1), early]
    assert assumptions_of(repo, "demo") == SpecAssumptions(entries=(early, late))
    assert assumptions_of(repo, "unknown") == SpecAssumptions()


def test_a_log_that_cannot_be_read_is_reported_not_raised() -> None:
    """The reason comes back as text, with no entries, so the caller can still do its work."""
    logged = assumptions_of(UnreadableLogRepository(), "demo")
    assert (logged.entries, logged.log_error) == ((), LOG_ERROR)


@pytest.mark.parametrize("status", list(RuleStatus))
def test_a_report_carries_the_spec_s_assumptions_and_they_change_no_verdict(
    status: RuleStatus,
) -> None:
    """Logged or not, the gates decide alone; another spec's entries are left out."""
    repo = FakeRepository(preloaded=make_loaded())
    verifier = _verifier(repo, status)
    before = verifier.verify(Mode.IMPLEMENTATION)
    mine = _logged("demo", "a guess")
    repo.logged += [_logged("other", "not mine"), mine]
    after = verifier.verify(Mode.IMPLEMENTATION)
    assert (before.assumptions, after.assumptions) == ((), (mine,))
    assert (before.assumption_log_error, after.assumption_log_error) == (None, None)
    assert (after.results, after.passed, after.warnings) == (
        before.results,
        before.passed,
        before.warnings,
    )


def test_a_report_says_why_it_lists_no_assumptions_and_fails_nothing() -> None:
    """With a log that cannot be read the gates still run, and the verdict is theirs."""
    report = _verifier(UnreadableLogRepository(preloaded=make_loaded())).verify(Mode.AUTHORING)
    assert (report.passed, report.warnings, report.assumptions) == (True, 0, ())
    assert report.assumption_log_error == LOG_ERROR
