"""Spec creation and activation against the real filesystem repository."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.services.spec_draft import SpecDraft
from specguard.services.spec_service import SpecService
from tests.fake_runners import FakeChangeSet


def _service(root: Path) -> tuple[SpecService, FsSpecRepository]:
    """Build a SpecService over a real repository rooted at root."""
    repo = FsSpecRepository(root)
    return SpecService(repo, FakeChangeSet()), repo


@pytest.mark.parametrize("spec_id", ["on", "yes", "true", "null", "1234", "0755", "1_000"])
def test_yaml_keyword_and_numeric_slugs_round_trip(tmp_path: Path, spec_id: str) -> None:
    """Slugs YAML would read as bool, null or int stay strings through init and reload."""
    loaded = _service(tmp_path)[0].init_spec(SpecDraft(spec_id, ("a.py",)), approve=True)
    assert loaded.spec.id == spec_id


def test_unicode_text_round_trips(tmp_path: Path) -> None:
    """Emoji, accents, quotes and YAML-special line separators survive init and reload."""
    text = 'Fix 😀 café "quoted" \\ back\u2028line\x85next\x7fdel\ufffeend'
    draft = SpecDraft("uni", ("src/café.py",), "echo '😀'", title=text, intent=text)
    loaded = _service(tmp_path)[0].init_spec(draft, approve=True)
    assert (loaded.spec.title, loaded.spec.intent) == (text, text)
    assert loaded.spec.touches == ("src/café.py",)
    assert loaded.spec.invariants[0].command == "echo '😀'"


def test_undecodable_cli_text_is_a_clean_validation_error(tmp_path: Path) -> None:
    """A lone surrogate (undecodable argv byte) is rejected cleanly, and nothing is written."""
    with pytest.raises(SpecValidationError, match="title"):
        _service(tmp_path)[0].init_spec(SpecDraft("x", ("a.py",), title="bad\udcff"), approve=True)
    assert not (tmp_path / "specs").exists()


def test_rejected_spec_never_replaces_the_active_one(tmp_path: Path) -> None:
    """An over-budget or invalid spec is refused and the previous active spec stays active."""
    service, repo = _service(tmp_path)
    good = service.init_spec(SpecDraft("good", ("a.py",)), approve=True)
    big = "id: big\ntitle: t\nintent: i\ntouches: [a.py]\n" + "# pad\n" * 60
    (tmp_path / "big.spec.yaml").write_text(big, encoding="utf-8")
    (tmp_path / "bad.spec.yaml").write_text("id: bad\n", encoding="utf-8")
    for path, reason in (("big.spec.yaml", "limit is 50"), ("bad.spec.yaml", "invalid spec")):
        with pytest.raises(SpecValidationError, match=reason):
            service.activate(path, approve=True)
        assert repo.load_active() == good


def test_activation_stores_a_canonical_root_relative_path(tmp_path: Path) -> None:
    """Absolute and dotted paths are stored root-relative, so bookkeeping checks match."""
    service, repo = _service(tmp_path)
    service.init_spec(SpecDraft("x", ("a.py",)), approve=True)
    for alias in (str(tmp_path / "specs" / "x.spec.yaml"), "specs/../specs/./x.spec.yaml"):
        assert service.activate(alias, approve=True).path == "specs/x.spec.yaml"
    assert (tmp_path / ".specguard" / "active").read_text("utf-8") == "specs/x.spec.yaml\n"
    assert not (tmp_path / ".specguard" / "active.tmp").exists()
    assert repo.load_active().path == "specs/x.spec.yaml"
