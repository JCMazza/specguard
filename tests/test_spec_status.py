"""SpecStatus: what an agent is told about a spec, and what it is never told."""

import pytest

from specguard.domain.models import ApprovalRecord
from specguard.domain.spec_status import SpecStatus
from specguard.services.approval_service import ApprovalService
from specguard.services.spec_status import spec_status
from tests.builders import FINGERPRINT, SPEC_PATH, make_loaded
from tests.fake_runners import FakeChangeSet
from tests.fake_state import FakeApprovalStore
from tests.fakes import FakeLockedFiles, FakeRepository


def _status(recorded: str | None) -> SpecStatus:
    """Ask the approval service about the demo spec, with `recorded` as its stored approval."""
    store, loaded = FakeApprovalStore(), make_loaded()
    if recorded is not None:
        store.approve(loaded.path, ApprovalRecord(fingerprint=recorded))
    service = ApprovalService(FakeRepository(), store, FakeChangeSet(), FakeLockedFiles())
    return service.status(loaded)


@pytest.mark.parametrize(
    ("recorded", "approved"), [(None, False), (FINGERPRINT, True), ("an-earlier-text", False)]
)
def test_status_says_whether_exactly_this_text_is_approved(
    recorded: str | None, approved: bool
) -> None:
    """Only an approval recorded for this path with this fingerprint counts."""
    status, loaded = _status(recorded), make_loaded()
    assert (status.spec, status.path, status.line_count) == (loaded.spec, SPEC_PATH, 10)
    assert status.approved is approved


def test_status_has_no_field_for_the_fingerprint() -> None:
    """The digest that an approval records is not part of what an agent is given."""
    assert set(SpecStatus.model_fields) == {"spec", "path", "line_count", "approved", "next_step"}
    assert FINGERPRINT not in _status(FINGERPRINT).model_dump_json()


def test_an_unapproved_spec_sends_the_agent_to_the_user() -> None:
    """The agent is told who approves, not to code yet, and how to revise its proposal."""
    step = spec_status(make_loaded(), approved=False).next_step
    assert f"ask the user to review {SPEC_PATH} and run `specguard approve`" in step
    assert "never run it yourself" in step
    assert "write no code until" in step
    assert f"edit {SPEC_PATH}, then ask the user to approve again" in step


def test_an_approved_spec_sends_the_agent_to_work() -> None:
    """The agent is told to implement, log its guesses and verify, and nothing about approving."""
    step = spec_status(make_loaded(), approved=True).next_step
    assert ("log_assumption" in step, "verify_implementation" in step) == (True, True)
    assert "specguard approve" not in step
