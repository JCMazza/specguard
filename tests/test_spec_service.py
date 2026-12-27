"""SpecService orchestration with an in-memory repository."""

import pytest

from specguard.domain.conventions import MAX_SPEC_LINES
from specguard.domain.exceptions import (
    CommandExecutionError,
    SpecValidationError,
    StateError,
)
from specguard.domain.models import ApprovalRecord, LoadedSpec
from specguard.services.spec_service import SpecService
from tests.builders import YAML_BASE, make_draft
from tests.fake_runners import HEAD_SHA, FakeChangeSet
from tests.fake_state import FakeApprovalStore, UnwritableStore
from tests.fakes import FakeRepository

X = "specs/x.spec.yaml"
APPROVED = ApprovalRecord(fingerprint="approved-earlier")
REVOKED = ApprovalRecord(fingerprint="approved-earlier", revoked=True)


class UnloadableRepository(FakeRepository):
    """A repository whose saved specs do not load back, as after a rendering defect."""

    def load_spec(self, spec_path: str) -> LoadedSpec:
        """Refuse every spec."""
        raise SpecValidationError(f"{spec_path}: malformed")


def _service(repo: FakeRepository | None = None) -> tuple[SpecService, FakeRepository]:
    """Build a SpecService over a (fresh by default) fake repository and a HEAD-only VCS."""
    repo = repo or FakeRepository()
    return SpecService(repo, FakeApprovalStore(), FakeChangeSet()), repo


def test_init_spec_writes_activates_and_stays_within_budget() -> None:
    """Creating a spec writes parseable YAML, activates it and stays within 50 lines."""
    service, _ = _service()
    loaded = service.init_spec(make_draft("login", title='Title: with "quotes"'))
    assert loaded.path == "specs/login.spec.yaml"
    assert loaded.spec.title == 'Title: with "quotes"'
    assert loaded.spec.invariants[0].argv == ("pytest", "-q")
    assert loaded.line_count <= MAX_SPEC_LINES
    assert loaded.spec.base_ref == HEAD_SHA
    assert service.active_spec() == loaded


def test_init_spec_never_approves_and_revokes_an_approval_left_at_its_path() -> None:
    """A new file is a proposal, even where an approved spec of that name used to be."""
    store = FakeApprovalStore()
    store.approve(X, APPROVED)
    SpecService(FakeRepository(), store, FakeChangeSet()).init_spec(make_draft())
    assert (store.active, store.approvals) == (X, {X: REVOKED})


@pytest.mark.parametrize(
    ("draft_id", "touches", "reason"),
    [("Bad Id", ("a.py",), "Invalid spec 'Bad Id': id"), ("big", ("f.py",) * 60, "limit is 50")],
)
def test_init_spec_rejects_a_bad_draft_before_writing(
    draft_id: str, touches: tuple[str, ...], reason: str
) -> None:
    """An invalid id names its field, a bloated spec its size, and neither touches the disk."""
    service, repo = _service()
    with pytest.raises(SpecValidationError, match=reason):
        service.init_spec(make_draft(draft_id, touches))
    assert repo.files == {}


def test_init_spec_refuses_to_overwrite() -> None:
    """Re-running init for an existing id never clobbers or removes the contract."""
    service, repo = _service()
    service.init_spec(make_draft())
    with pytest.raises(SpecValidationError, match="exists"):
        service.init_spec(make_draft())
    assert list(repo.files) == [X]


@pytest.mark.parametrize(
    ("repo", "store", "error"),
    [
        (FakeRepository(), UnwritableStore(), StateError),
        (UnloadableRepository(), FakeApprovalStore(), SpecValidationError),
    ],
    ids=["state cannot be saved", "file does not load back"],
)
def test_init_spec_leaves_no_file_when_a_later_step_fails(
    repo: FakeRepository, store: FakeApprovalStore, error: type[Exception]
) -> None:
    """A spec that could not be activated is removed, so the same init can be repeated."""
    with pytest.raises(error):
        SpecService(repo, store, FakeChangeSet()).init_spec(make_draft())
    assert (repo.files, store.active) == ({}, None)


def test_activate_rejects_hand_written_bloated_spec() -> None:
    """Activating an over-budget hand-written spec fails with its line count."""
    body = "id: big\ntitle: t\nintent: i\ntouches: [a.py]\n" + YAML_BASE + "# pad\n" * 60
    service, _ = _service(FakeRepository(files={"specs/big.spec.yaml": body}))
    with pytest.raises(SpecValidationError, match="65 lines"):
        service.activate("specs/big.spec.yaml", keep_approval=True)


def test_init_spec_pins_requested_base_and_rejects_unknown_refs() -> None:
    """--base resolves through the VCS port; unknown refs fail before anything is written."""
    repo = FakeRepository()
    service = SpecService(repo, FakeApprovalStore(), FakeChangeSet(commits={"main": "b" * 40}))
    assert service.init_spec(make_draft(base="main")).spec.base_ref == "b" * 40
    with pytest.raises(CommandExecutionError, match="'HEAD' does not resolve"):
        service.init_spec(make_draft("other"))
    assert list(repo.files) == [X]
