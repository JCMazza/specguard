"""SpecService orchestration with an in-memory repository."""

import pytest

from specguard.domain.exceptions import NoActiveSpecError, SpecValidationError
from specguard.domain.models import MAX_SPEC_LINES
from specguard.services.spec_service import SpecService
from tests.fakes import FakeRepository


def _service(repo: FakeRepository | None = None) -> tuple[SpecService, FakeRepository]:
    """Build a SpecService over a (fresh by default) fake repository."""
    repo = repo or FakeRepository()
    return SpecService(repo), repo


def test_init_spec_writes_activates_and_stays_within_budget() -> None:
    """Creating a spec writes parseable YAML, activates it and stays within 50 lines."""
    service, repo = _service()
    loaded = service.init_spec("login", 'Title: with "quotes"', ["src/a.py"], "pytest -q")
    assert loaded.path == "specs/login.spec.yaml"
    assert loaded.spec.title == 'Title: with "quotes"'
    assert loaded.spec.invariants[0].argv == ("pytest", "-q")
    assert loaded.line_count <= MAX_SPEC_LINES
    assert repo.active == loaded


def test_init_spec_rejects_invalid_id_with_clear_message() -> None:
    """Invalid input names the offending field and writes nothing."""
    service, repo = _service()
    with pytest.raises(SpecValidationError, match="Invalid spec 'Bad Id': id"):
        service.init_spec("Bad Id", "t", ["a.py"], "pytest")
    assert repo.files == {}


def test_init_spec_rejects_bloated_spec_before_writing() -> None:
    """A spec that would exceed the budget is refused before touching disk."""
    service, repo = _service()
    touches = [f"src/f{i}.py" for i in range(60)]
    with pytest.raises(SpecValidationError, match="limit is 50"):
        service.init_spec("big", "t", touches, "pytest")
    assert repo.files == {}


def test_init_spec_refuses_to_overwrite() -> None:
    """Re-running init for an existing id never clobbers the contract."""
    service, _ = _service()
    service.init_spec("x", "t", ["a.py"], "pytest")
    with pytest.raises(SpecValidationError, match="exists"):
        service.init_spec("x", "t", ["a.py"], "pytest")


def test_activate_rejects_hand_written_bloated_spec() -> None:
    """Activating an over-budget hand-written spec fails with its line count."""
    body = "id: big\ntitle: t\nintent: i\ntouches: [a.py]\n" + "# pad\n" * 60
    service, _ = _service(FakeRepository(files={"specs/big.spec.yaml": body}))
    with pytest.raises(SpecValidationError, match="64 lines"):
        service.activate("specs/big.spec.yaml")


def test_active_spec_round_trip_and_missing() -> None:
    """active_spec returns what init activated, and raises when nothing is active."""
    service, _ = _service()
    with pytest.raises(NoActiveSpecError):
        service.active_spec()
    loaded = service.init_spec("x", "t", ["a.py"], "pytest")
    assert service.active_spec() == loaded
