"""ApprovalService.review: the facts a person is shown before approving a contract."""

import pytest

from specguard.domain.models import ApprovalRecord, LoadedSpec
from specguard.services.approval_service import LEGACY_APPROVAL_FILE, ApprovalService
from tests.builders import FINGERPRINT, make_loaded, make_spec
from tests.fake_runners import HEAD_SHA, FakeChangeSet
from tests.fake_state import FakeApprovalStore
from tests.fakes import FakeRepository

OLD_SHA = "b" * 40
COMMITS = {"HEAD": HEAD_SHA, HEAD_SHA: HEAD_SHA, "main": HEAD_SHA, "old": OLD_SHA, OLD_SHA: OLD_SHA}


def _based_on(base_ref: str) -> LoadedSpec:
    """Return a loaded spec whose diff base is base_ref."""
    return make_loaded(make_spec().model_copy(update={"base_ref": base_ref}))


def _service(
    store: FakeApprovalStore | None = None,
    files: dict[str, str] | None = None,
    commits: dict[str, str] | None = None,
) -> ApprovalService:
    """Build the service over fakes: no approvals, no project files, COMMITS as history."""
    changes = FakeChangeSet(commits=COMMITS if commits is None else commits)
    return ApprovalService(FakeRepository(files), store or FakeApprovalStore(), changes)


@pytest.mark.parametrize(
    ("recorded", "approved"), [(None, False), (FINGERPRINT, True), ("an-earlier-text", False)]
)
def test_a_review_says_whether_exactly_this_text_is_approved(
    recorded: str | None, approved: bool
) -> None:
    """Only an approval recorded for this path with this fingerprint counts."""
    store, loaded = FakeApprovalStore(), make_loaded()
    if recorded is not None:
        store.approve(loaded.path, ApprovalRecord(fingerprint=recorded))
    review = _service(store).review(loaded)
    assert (review.loaded, review.approved) == (loaded, approved)


@pytest.mark.parametrize(
    ("base_ref", "is_head"),
    [("HEAD", True), (HEAD_SHA, True), ("main", True), ("old", False), (OLD_SHA, False)],
)
def test_a_review_says_whether_the_base_is_the_current_head(base_ref: str, is_head: bool) -> None:
    """The base is compared by commit, so a sha, a branch and HEAD itself all agree."""
    assert _service().review(_based_on(base_ref)).base_is_head is is_head


@pytest.mark.parametrize("commits", [{}, {"HEAD": HEAD_SHA}, {"gone": HEAD_SHA}])
def test_a_base_that_cannot_be_compared_is_not_called_the_head(commits: dict[str, str]) -> None:
    """With no history, or a base git does not know, the review claims nothing."""
    assert _service(commits=commits).review(_based_on("gone")).base_is_head is False


@pytest.mark.parametrize(
    ("files", "legacy"), [({}, False), ({LEGACY_APPROVAL_FILE: "f00\n"}, True)]
)
def test_a_review_notices_a_legacy_approval_file(files: dict[str, str], legacy: bool) -> None:
    """The file specguard 0.3 kept in the repository is reported, never read as an approval."""
    review = _service(files=files).review(make_loaded())
    assert (review.legacy_approval_file, review.approved) == (legacy, False)
