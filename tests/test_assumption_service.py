"""AssumptionService: logging and listing with an injected clock."""

from datetime import UTC, datetime, timedelta

import pytest

from specguard.domain.exceptions import NoActiveSpecError, SpecValidationError
from specguard.domain.logged_text import MAX_ASSUMPTION_CHARS
from specguard.domain.models import Assumption
from specguard.services.assumption_service import AssumptionService, utc_now
from tests.builders import make_loaded
from tests.fake_state import active_fakes
from tests.fakes import FakeRepository

FIXED = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def _service(active: bool = True) -> tuple[AssumptionService, FakeRepository]:
    """Build a service with a fixed clock over fakes, optionally with an active spec."""
    repo, store = active_fakes(make_loaded())
    if not active:
        store.clear_active()
    return AssumptionService(repo, store, clock=lambda: FIXED), repo


def test_log_strips_stamps_and_persists() -> None:
    """Text is trimmed, stamped with the injected clock and attributed to the active spec."""
    service, repo = _service()
    assumption = service.log("  Emails are case-insensitive.  ").assumption
    assert assumption.text == "Emails are case-insensitive."
    assert (assumption.spec_id, assumption.logged_at) == ("demo", FIXED)
    assert repo.logged == [assumption]


@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_log_rejects_blank(text: str) -> None:
    """Whitespace-only assumptions are rejected and nothing is stored."""
    service, repo = _service()
    with pytest.raises(SpecValidationError):
        service.log(text)
    assert repo.logged == []


def test_log_rejects_a_text_over_the_limit_and_says_what_the_limit_is() -> None:
    """Surrounding whitespace does not count; one character more is refused and not stored."""
    service, repo = _service()
    longest = "x" * MAX_ASSUMPTION_CHARS
    assert service.log(f"  {longest}\n").assumption.text == longest
    with pytest.raises(SpecValidationError) as refused:
        service.log(longest + "y")
    assert str(refused.value) == (
        "Assumption text has 2001 characters; the limit is 2000. "
        "Shorten it, or log each guess on its own."
    )
    assert len(repo.logged) == 1


def test_log_rejects_a_text_that_is_not_unicode() -> None:
    """Bytes that are not UTF-8 arrive from the command line as lone surrogates."""
    service, repo = _service()
    with pytest.raises(SpecValidationError, match="not valid UTF-8"):
        service.log("caf\udce9")
    assert repo.logged == []


def test_log_requires_active_spec() -> None:
    """An assumption must belong to a spec."""
    service, _ = _service(active=False)
    with pytest.raises(NoActiveSpecError):
        service.log("x")


def test_history_and_for_active_filter_by_spec() -> None:
    """history() lists everything or one spec; for_active() scopes to the active spec."""
    service, repo = _service()
    first = service.log("a").assumption
    other = first.model_copy(update={"spec_id": "other"})
    repo.append_assumption(other)
    assert service.history() == (first, other)
    assert service.history("missing") == ()
    assert service.for_active() == (first,)


def test_listings_are_ordered_by_timestamp_whatever_the_order_in_the_log() -> None:
    """A union merge puts one branch's lines after the other's; listings stay oldest first."""
    service, repo = _service()
    late, early, tied = (
        Assumption(spec_id="demo", text=text, logged_at=FIXED + timedelta(hours=hours))
        for text, hours in (("late", 2), ("early", 1), ("logged with late", 2))
    )
    for item in (late, early, tied):
        repo.append_assumption(item)
    assert service.history() == service.for_active() == (early, late, tied)


def test_log_answers_with_the_count_for_its_own_spec() -> None:
    """Entries logged against other specs do not count towards the active one."""
    service, repo = _service()
    repo.append_assumption(Assumption(spec_id="other", text="not mine", logged_at=FIXED))
    counts = [service.log(text).logged_for_spec for text in ("first", "second")]
    assert counts == [1, 2]


def test_default_clock_is_timezone_aware() -> None:
    """The production clock returns aware UTC timestamps."""
    assert utc_now().tzinfo is UTC
    assert AssumptionService(*active_fakes(make_loaded())).log("a").assumption.logged_at.tzinfo
