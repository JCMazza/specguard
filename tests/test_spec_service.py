"""SpecService orchestration with an in-memory repository."""

from datetime import UTC, datetime

import pytest

from specguard.domain.exceptions import NoActiveSpecError, SpecValidationError
from specguard.domain.models import MAX_SPEC_LINES
from specguard.services.spec_service import SpecService
from tests.fakes import FakeRepository, make_loaded

FIXED = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def _service(repo: FakeRepository | None = None) -> tuple[SpecService, FakeRepository]:
    repo = repo or FakeRepository()
    return SpecService(repo, clock=lambda: FIXED), repo


def test_init_spec_writes_activates_and_stays_within_budget() -> None:
    service, repo = _service()
    loaded = service.init_spec("login", 'Title: with "quotes"', ["src/a.py"], "pytest -q")
    assert loaded.path == "specs/login.spec.yaml"
    assert loaded.spec.title == 'Title: with "quotes"'
    assert loaded.spec.invariants[0].argv == ("pytest", "-q")
    assert loaded.line_count <= MAX_SPEC_LINES
    assert repo.active == loaded


def test_init_spec_rejects_invalid_id_with_clear_message() -> None:
    service, repo = _service()
    with pytest.raises(SpecValidationError, match="Invalid spec 'Bad Id': id"):
        service.init_spec("Bad Id", "t", ["a.py"], "pytest")
    assert repo.files == {}


def test_init_spec_rejects_bloated_spec_before_writing() -> None:
    service, repo = _service()
    touches = [f"src/f{i}.py" for i in range(60)]
    with pytest.raises(SpecValidationError, match="limit is 50"):
        service.init_spec("big", "t", touches, "pytest")
    assert repo.files == {}


def test_init_spec_refuses_to_overwrite() -> None:
    service, _ = _service()
    service.init_spec("x", "t", ["a.py"], "pytest")
    with pytest.raises(SpecValidationError, match="exists"):
        service.init_spec("x", "t", ["a.py"], "pytest")


def test_activate_rejects_hand_written_bloated_spec() -> None:
    body = "id: big\ntitle: t\nintent: i\ntouches: [a.py]\n" + "# pad\n" * 60
    service, _ = _service(FakeRepository(files={"specs/big.spec.yaml": body}))
    with pytest.raises(SpecValidationError, match="64 lines"):
        service.activate("specs/big.spec.yaml")


def test_active_spec_propagates_missing_active() -> None:
    service, _ = _service()
    with pytest.raises(NoActiveSpecError):
        service.active_spec()


def test_log_assumption_strips_stamps_and_persists() -> None:
    service, repo = _service(FakeRepository(active=make_loaded()))
    assumption = service.log_assumption("  Emails are case-insensitive.  ")
    assert assumption.text == "Emails are case-insensitive."
    assert assumption.spec_id == "demo"
    assert assumption.logged_at == FIXED
    assert repo.logged == [assumption]
    assert service.active_spec() == repo.active


@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_log_assumption_rejects_blank(text: str) -> None:
    service, repo = _service(FakeRepository(active=make_loaded()))
    with pytest.raises(SpecValidationError):
        service.log_assumption(text)
    assert repo.logged == []


def test_log_assumption_requires_active_spec() -> None:
    service, _ = _service()
    with pytest.raises(NoActiveSpecError):
        service.log_assumption("x")


def test_assumptions_filter_by_spec() -> None:
    service, repo = _service(FakeRepository(active=make_loaded()))
    first = service.log_assumption("a")
    other = first.model_copy(update={"spec_id": "other"})
    repo.append_assumption(other)
    assert service.assumptions() == (first, other)
    assert service.assumptions("demo") == (first,)
    assert service.assumptions("missing") == ()


def test_default_clock_is_timezone_aware() -> None:
    service = SpecService(FakeRepository(active=make_loaded()))
    assert service.log_assumption("a").logged_at.tzinfo is not None
