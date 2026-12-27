"""ApprovalService: what a person is shown before approving, and how approval is kept."""

import pytest

from specguard.domain.models import ApprovalRecord, LoadedSpec, LockedFile
from specguard.domain.policy import Policy
from specguard.services.approval_service import LEGACY_APPROVAL_FILE, ApprovalService
from specguard.services.spec_service import SpecService
from tests.builders import FINGERPRINT, SPEC_PATH, make_draft, make_loaded, make_spec
from tests.fake_runners import HEAD_SHA, FakeChangeSet
from tests.fake_state import FakeApprovalStore
from tests.fakes import FakeLockedFiles, FakeRepository

OLD_SHA, GONE_SHA = "b" * 40, "c" * 40
PINNED = (LockedFile(path="tests/a.locked.test.py", sha256="1"),)
COMMITS = {"HEAD": HEAD_SHA, "old": OLD_SHA}


def _based_on(base_ref: str) -> LoadedSpec:
    """Return a loaded spec whose diff base is base_ref."""
    return make_loaded(make_spec(base_ref=base_ref))


def _service(
    store: FakeApprovalStore | None = None,
    files: dict[str, str] | None = None,
    commits: dict[str, str] | None = None,
    locked: FakeLockedFiles | None = None,
) -> ApprovalService:
    """Build the service over fakes: no approvals, files or locked files; COMMITS as history."""
    changes = FakeChangeSet(commits=COMMITS if commits is None else commits)
    store, locked, repo = (
        store or FakeApprovalStore(),
        locked or FakeLockedFiles(),
        FakeRepository(files),
    )
    return ApprovalService(repo, store, changes, locked, log=repo)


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


@pytest.mark.parametrize(("base_ref", "is_head"), [(HEAD_SHA, True), (OLD_SHA, False)])
def test_a_review_says_whether_the_base_is_the_current_head(base_ref: str, is_head: bool) -> None:
    """The pinned base is compared with the commit that HEAD names when the review is made."""
    assert _service().review(_based_on(base_ref)).base_is_head is is_head


@pytest.mark.parametrize("commits", [{}, {"HEAD": HEAD_SHA}, {"detached": GONE_SHA}])
def test_a_base_that_cannot_be_compared_is_not_called_the_head(commits: dict[str, str]) -> None:
    """With no history, a base git does not know, or no HEAD, the review claims nothing.

    Only a base that is not found is a problem: `check` can compare with one that is.
    """
    review = _service(commits=commits).review(_based_on(GONE_SHA))
    assert (review.base_is_head, review.base_problem is None) == (False, "detached" in commits)


@pytest.mark.parametrize(
    ("files", "legacy"), [({}, False), ({LEGACY_APPROVAL_FILE: "f00\n"}, True)]
)
def test_a_review_notices_a_legacy_approval_file(files: dict[str, str], legacy: bool) -> None:
    """The file specguard 0.3 kept in the repository is reported, never read as an approval."""
    review = _service(files=files).review(make_loaded())
    assert (review.legacy_approval_file, review.approved) == (legacy, False)


def test_approving_a_review_records_exactly_the_text_that_was_reviewed() -> None:
    """The record pins the reviewed fingerprint, so a later edit is unapproved again."""
    store, loaded = FakeApprovalStore(), make_loaded()
    service = _service(store)
    service.approve(service.review(loaded))
    edited = loaded.model_copy(update={"fingerprint": "edited-after-review"})
    assert store.approvals == {loaded.path: ApprovalRecord(fingerprint=FINGERPRINT)}
    assert (service.review(loaded).approved, service.review(edited).approved) == (True, False)


def test_a_review_carries_the_files_the_spec_locks_now() -> None:
    """The snapshot is taken with the spec's own patterns, when the review is made."""
    locked, patterns = FakeLockedFiles(PINNED), ("conftest.py", "tests/acceptance/*")
    spec = make_spec().model_copy(update={"policy": Policy(locked_patterns=patterns)})
    review = _service(locked=locked).review(make_loaded(spec))
    assert (review.locked, locked.asked) == (PINNED, [patterns])


def test_approving_records_the_locked_files_that_were_reviewed() -> None:
    """A locked file changed between review and approval is not the one that gets pinned."""
    store, locked = FakeApprovalStore(), FakeLockedFiles(PINNED)
    service = _service(store, locked=locked)
    review = service.review(make_loaded())
    locked.files = (LockedFile(path="tests/a.locked.test.py", sha256="edited-after-review"),)
    service.approve(review)
    assert store.approvals == {SPEC_PATH: ApprovalRecord(fingerprint=FINGERPRINT, locked=PINNED)}


@pytest.mark.parametrize("keep_approval", [True, False])
def test_activating_a_spec_keeps_its_approval_only_when_told_to(keep_approval: bool) -> None:
    """Switching specs never grants approval, and drops a stored one unless a person asked."""
    repo, store = FakeRepository(), FakeApprovalStore()
    specs, approvals = SpecService(repo, store, FakeChangeSet()), _service(store)
    proposed = specs.init_spec(make_draft())
    approvals.approve(approvals.review(proposed))
    again = specs.activate(proposed.path, keep_approval=keep_approval)
    assert (again, approvals.review(again).approved) == (proposed, keep_approval)
