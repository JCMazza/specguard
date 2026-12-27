"""Spec creation and activation against the real filesystem repository."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import SpecNotFoundError, SpecValidationError
from specguard.services.spec_draft import SpecDraft
from tests.conftest import disk_spec_service


@pytest.mark.parametrize("spec_id", ["on", "yes", "true", "null", "1234", "0755", "1_000"])
def test_yaml_keyword_and_numeric_slugs_round_trip(tmp_path: Path, spec_id: str) -> None:
    """Slugs YAML would read as bool, null or int stay strings through init and reload."""
    loaded = disk_spec_service(tmp_path)[0].init_spec(SpecDraft(spec_id, ("a.py",)), approve=True)
    assert loaded.spec.id == spec_id


def test_unicode_text_round_trips(tmp_path: Path) -> None:
    """Emoji, accents, quotes and YAML-special line separators survive init and reload."""
    text = 'Fix 😀 café "quoted" \\ back\u2028line\x85next\x7fdel\ufffeend'
    draft = SpecDraft("uni", ("src/café.py",), "echo '😀'", title=text, intent=text)
    loaded = disk_spec_service(tmp_path)[0].init_spec(draft, approve=True)
    assert (loaded.spec.title, loaded.spec.intent) == (text, text)
    assert loaded.spec.touches == ("src/café.py",)
    assert loaded.spec.invariants[0].command == "echo '😀'"


def test_undecodable_cli_text_is_a_clean_validation_error(tmp_path: Path) -> None:
    """A lone surrogate (undecodable argv byte) is rejected cleanly, and nothing is written."""
    with pytest.raises(SpecValidationError, match="title"):
        disk_spec_service(tmp_path)[0].init_spec(
            SpecDraft("x", ("a.py",), title="bad\udcff"), approve=True
        )
    assert not (tmp_path / "specs").exists()


def test_rejected_spec_never_replaces_the_active_one(tmp_path: Path) -> None:
    """An over-budget or invalid spec is refused and the previous active spec stays active."""
    service, _ = disk_spec_service(tmp_path)
    good = service.init_spec(SpecDraft("good", ("a.py",)), approve=True)
    big = "id: big\ntitle: t\nintent: i\ntouches: [a.py]\n" + "# pad\n" * 60
    (tmp_path / "big.spec.yaml").write_text(big, encoding="utf-8")
    (tmp_path / "bad.spec.yaml").write_text("id: bad\n", encoding="utf-8")
    for path, reason in (("big.spec.yaml", "limit is 50"), ("bad.spec.yaml", "invalid spec")):
        with pytest.raises(SpecValidationError, match=reason):
            service.activate(path, approve=True)
        assert service.active_spec() == good


def test_activation_stores_a_canonical_root_relative_path(tmp_path: Path) -> None:
    """Absolute and dotted paths are stored root-relative, so bookkeeping checks match."""
    service, store = disk_spec_service(tmp_path)
    service.init_spec(SpecDraft("x", ("a.py",)), approve=True)
    for alias in (str(tmp_path / "specs" / "x.spec.yaml"), "specs/../specs/./x.spec.yaml"):
        assert service.activate(alias, approve=True).path == "specs/x.spec.yaml"
    assert store.active_path() == "specs/x.spec.yaml"
    assert service.active_spec().path == "specs/x.spec.yaml"


def test_a_deleted_active_spec_is_reported_as_missing(tmp_path: Path) -> None:
    """A pointer to a spec file that has since been removed names the missing file."""
    service, _ = disk_spec_service(tmp_path)
    service.init_spec(SpecDraft("gone", ("a.py",)), approve=True)
    (tmp_path / "specs/gone.spec.yaml").unlink()
    with pytest.raises(SpecNotFoundError, match="does not exist"):
        service.active_spec()
