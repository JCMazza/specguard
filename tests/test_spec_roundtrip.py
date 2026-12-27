"""Spec creation and activation against the real filesystem repository."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import NoActiveSpecError, SpecNotFoundError, SpecValidationError
from tests.builders import YAML_BASE, make_draft
from tests.conftest import disk_spec_service


@pytest.mark.parametrize("spec_id", ["on", "yes", "true", "null", "1234", "0755", "1_000"])
def test_yaml_keyword_and_numeric_slugs_round_trip(tmp_path: Path, spec_id: str) -> None:
    """Slugs YAML would read as bool, null or int stay strings through init and reload."""
    loaded = disk_spec_service(tmp_path)[0].init_spec(make_draft(spec_id))
    assert loaded.spec.id == spec_id


def test_unicode_text_round_trips(tmp_path: Path) -> None:
    """Emoji, accents, quotes and YAML-special line separators survive init and reload."""
    text = 'Fix 😀 café "quoted" \\ back\u2028line\x85next\x7fdel\ufffeend'
    draft = make_draft("uni", ("src/café.py",), "echo '😀'", title=text, intent=text)
    loaded = disk_spec_service(tmp_path)[0].init_spec(draft)
    assert (loaded.spec.title, loaded.spec.intent) == (text, text)
    assert loaded.spec.touches == ("src/café.py",)
    assert loaded.spec.invariants[0].command == "echo '😀'"


def test_undecodable_cli_text_is_a_clean_validation_error(tmp_path: Path) -> None:
    """A lone surrogate (undecodable argv byte) is rejected cleanly, and nothing is written."""
    with pytest.raises(SpecValidationError, match="title"):
        disk_spec_service(tmp_path)[0].init_spec(make_draft(title="bad\udcff"))
    assert not (tmp_path / "specs").exists()


def test_rejected_spec_never_replaces_the_active_one(tmp_path: Path) -> None:
    """An over-budget or invalid spec is refused and the previous active spec stays active."""
    service, _ = disk_spec_service(tmp_path)
    good = service.init_spec(make_draft("good"))
    big = "id: big\ntitle: t\nintent: i\ntouches: [a.py]\n" + YAML_BASE + "# pad\n" * 60
    (tmp_path / "big.spec.yaml").write_text(big, encoding="utf-8")
    (tmp_path / "bad.spec.yaml").write_text("id: bad\n", encoding="utf-8")
    for path, reason in (("big.spec.yaml", "limit is 50"), ("bad.spec.yaml", "invalid spec")):
        with pytest.raises(SpecValidationError, match=reason):
            service.activate(path, keep_approval=True)
        assert service.active_spec() == good


def test_activation_stores_a_canonical_root_relative_path(tmp_path: Path) -> None:
    """Absolute and dotted paths are stored root-relative, so bookkeeping checks match."""
    service, store = disk_spec_service(tmp_path)
    service.init_spec(make_draft())
    for alias in (str(tmp_path / "specs" / "x.spec.yaml"), "specs/../specs/./x.spec.yaml"):
        assert service.activate(alias, keep_approval=True).path == "specs/x.spec.yaml"
    assert store.active_path() == "specs/x.spec.yaml"
    assert service.active_spec().path == "specs/x.spec.yaml"


def test_a_deleted_active_spec_is_reported_as_missing(tmp_path: Path) -> None:
    """A pointer to a spec file that has since been removed names the missing file."""
    service, _ = disk_spec_service(tmp_path)
    service.init_spec(make_draft("gone"))
    (tmp_path / "specs/gone.spec.yaml").unlink()
    with pytest.raises(SpecNotFoundError, match="does not exist"):
        service.active_spec()


def test_close_clears_the_pointer_and_names_what_was_closed(tmp_path: Path) -> None:
    """Closing returns the spec id (the path once the file is gone) and needs an active spec."""
    service, store = disk_spec_service(tmp_path)
    with pytest.raises(NoActiveSpecError, match="No active spec in project root"):
        service.close()
    path = service.init_spec(make_draft()).path
    assert (service.close(), store.active_path()) == ("x", None)
    service.activate(path, keep_approval=False)
    (tmp_path / path).unlink()
    assert (service.close(), store.active_path()) == (path, None)
