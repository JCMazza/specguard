"""SpecService orchestration with an in-memory repository."""

import pytest

from specguard.domain.exceptions import (
    CommandExecutionError,
    NoActiveSpecError,
    SpecValidationError,
    StateError,
)
from specguard.domain.models import MAX_SPEC_LINES
from specguard.services.spec_draft import SpecDraft
from specguard.services.spec_service import SpecService
from tests.fake_runners import HEAD_SHA, FakeChangeSet
from tests.fake_state import FakeApprovalStore, UnwritableStore
from tests.fakes import FakeRepository


def _service(repo: FakeRepository | None = None) -> tuple[SpecService, FakeRepository]:
    """Build a SpecService over a (fresh by default) fake repository and a HEAD-only VCS."""
    repo = repo or FakeRepository()
    return SpecService(repo, FakeApprovalStore(), FakeChangeSet()), repo


def _draft(spec_id: str = "x", touches: tuple[str, ...] = ("a.py",), **kw: str) -> SpecDraft:
    """Build a draft with sensible defaults; keyword args override title/check_cmd/base."""
    return SpecDraft(
        spec_id,
        touches,
        kw.get("check_cmd", "pytest"),
        title=kw.get("title", "t"),
        base=kw.get("base", "HEAD"),
    )


def test_init_spec_writes_activates_and_stays_within_budget() -> None:
    """Creating a spec writes parseable YAML, activates it and stays within 50 lines."""
    service, _ = _service()
    loaded = service.init_spec(
        _draft("login", title='Title: with "quotes"', check_cmd="pytest -q"), approve=True
    )
    assert loaded.path == "specs/login.spec.yaml"
    assert loaded.spec.title == 'Title: with "quotes"'
    assert loaded.spec.invariants[0].argv == ("pytest", "-q")
    assert loaded.line_count <= MAX_SPEC_LINES
    assert loaded.spec.base_ref == HEAD_SHA
    assert service.active_spec() == loaded


def test_draft_defaults_title_to_id_and_accepts_intent() -> None:
    """Without a title the id is used; a triage-locked intent replaces the placeholder."""
    spec = SpecDraft("cart-race", ("cart.py",), intent="Last write wins.").to_spec()
    assert (spec.title, spec.intent, spec.invariants[0].command) == (
        "cart-race",
        "Last write wins.",
        "pytest -q",
    )
    assert "Describe the single" in SpecDraft("x", ("a.py",)).to_spec().intent


def test_init_spec_rejects_invalid_id_with_clear_message() -> None:
    """Invalid input names the offending field and writes nothing."""
    service, repo = _service()
    with pytest.raises(SpecValidationError, match="Invalid spec 'Bad Id': id"):
        service.init_spec(_draft("Bad Id"), approve=True)
    assert repo.files == {}


def test_init_spec_rejects_bloated_spec_before_writing() -> None:
    """A spec that would exceed the budget is refused before touching disk."""
    service, repo = _service()
    touches = tuple(f"src/f{i}.py" for i in range(60))
    with pytest.raises(SpecValidationError, match="limit is 50"):
        service.init_spec(_draft("big", touches), approve=True)
    assert repo.files == {}


def test_init_spec_refuses_to_overwrite() -> None:
    """Re-running init for an existing id never clobbers the contract."""
    service, _ = _service()
    service.init_spec(_draft(), approve=True)
    with pytest.raises(SpecValidationError, match="exists"):
        service.init_spec(_draft(), approve=True)


def test_init_spec_leaves_no_file_when_state_cannot_be_saved() -> None:
    """A spec that could not be activated is removed, so the same init can be repeated."""
    repo = FakeRepository()
    with pytest.raises(StateError):
        SpecService(repo, UnwritableStore(), FakeChangeSet()).init_spec(_draft(), approve=True)
    assert repo.files == {}


def test_activate_rejects_hand_written_bloated_spec() -> None:
    """Activating an over-budget hand-written spec fails with its line count."""
    body = "id: big\ntitle: t\nintent: i\ntouches: [a.py]\n" + "# pad\n" * 60
    service, _ = _service(FakeRepository(files={"specs/big.spec.yaml": body}))
    with pytest.raises(SpecValidationError, match="64 lines"):
        service.activate("specs/big.spec.yaml", approve=True)


def test_active_spec_round_trip_and_missing() -> None:
    """active_spec returns what init activated, and raises when nothing is active."""
    service, _ = _service()
    with pytest.raises(NoActiveSpecError):
        service.active_spec()
    loaded = service.init_spec(_draft(), approve=True)
    assert service.active_spec() == loaded


def test_init_spec_pins_requested_base_and_rejects_unknown_refs() -> None:
    """--base resolves through the VCS port; unknown refs fail before anything is written."""
    repo = FakeRepository()
    service = SpecService(repo, FakeApprovalStore(), FakeChangeSet(commits={"main": "b" * 40}))
    assert service.init_spec(_draft(base="main"), approve=True).spec.base_ref == "b" * 40
    with pytest.raises(CommandExecutionError, match="'HEAD' does not resolve"):
        service.init_spec(_draft("other"), approve=True)
    assert list(repo.files) == ["specs/x.spec.yaml"]
