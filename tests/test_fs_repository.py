"""Integration tests for FsSpecRepository on a real temporary filesystem."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from specguard.domain.exceptions import SpecNotFoundError, SpecValidationError
from specguard.domain.models import Assumption
from specguard.infrastructure.fs_repository import FsSpecRepository
from tests.builders import TOML_BASE, YAML_BASE

YAML = "id: demo\ntitle: T\nintent: I\ntouches: [a.py]\n" + YAML_BASE


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    """A saved spec loads with its path and raw line count; nothing else is written."""
    repo = FsSpecRepository(tmp_path)
    path = repo.save_spec("demo", YAML)
    loaded = repo.load_spec(path)
    assert path == "specs/demo.spec.yaml"
    assert (loaded.spec.id, loaded.path, loaded.line_count) == ("demo", path, 5)
    assert [entry.name for entry in tmp_path.iterdir()] == ["specs"]


def test_loads_hand_written_toml_spec(tmp_path: Path) -> None:
    """Hand-written TOML specs anywhere in the project can be loaded."""
    spec = 'id = "t"\ntitle = "T"\nintent = "I"\ntouches = ["a"]\n' + TOML_BASE
    (tmp_path / "x.spec.toml").write_text(spec, encoding="utf-8")
    assert FsSpecRepository(tmp_path).load_spec("x.spec.toml").spec.id == "t"


def test_save_refuses_overwrite(tmp_path: Path) -> None:
    """Saving an existing id fails and leaves the original content intact."""
    repo = FsSpecRepository(tmp_path)
    repo.save_spec("demo", YAML)
    with pytest.raises(SpecValidationError) as caught:
        repo.save_spec("demo", "changed")
    assert str(caught.value) == (
        "Spec 'specs/demo.spec.yaml' already exists. Edit that file and ask the user to run "
        "`specguard approve`, or choose a new id."
    )
    assert (tmp_path / "specs/demo.spec.yaml").read_text(encoding="utf-8") == YAML


def test_the_repository_names_its_resolved_root(tmp_path: Path) -> None:
    """Messages can say which directory was searched, however the root was spelled."""
    (tmp_path / "sub").mkdir()
    assert FsSpecRepository(tmp_path / "sub" / "..").root == str(tmp_path.resolve())


def test_a_discarded_spec_is_deleted_and_its_id_is_free_again(tmp_path: Path) -> None:
    """discard_spec removes exactly the saved file, so the same id can be saved afresh."""
    repo = FsSpecRepository(tmp_path)
    path = repo.save_spec("demo", YAML)
    repo.save_spec("kept", YAML)
    repo.discard_spec(path)
    assert [entry.name for entry in (tmp_path / "specs").iterdir()] == ["kept.spec.yaml"]
    assert repo.save_spec("demo", YAML) == path


def test_saved_specs_use_lf_line_endings(tmp_path: Path) -> None:
    """Spec text reaches the disk byte for byte, so Windows does not commit CRLF."""
    path = FsSpecRepository(tmp_path).save_spec("demo", YAML)
    assert (tmp_path / path).read_bytes() == YAML.encode("utf-8")


def test_load_spec_requires_an_existing_file(tmp_path: Path) -> None:
    """Loading a missing spec names the path that was asked for."""
    with pytest.raises(SpecNotFoundError, match=r"'specs/nope\.spec\.yaml' does not exist"):
        FsSpecRepository(tmp_path).load_spec("specs/nope.spec.yaml")


def test_assumptions_append_and_list_in_order(tmp_path: Path) -> None:
    """Assumptions round-trip in order, newlines survive, and blank lines are skipped."""
    repo = FsSpecRepository(tmp_path)
    assert repo.list_assumptions() == ()
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    items = [Assumption(spec_id="demo", text=t, logged_at=stamp) for t in ("a", "b\nwith newline")]
    for item in items:
        repo.append_assumption(item)
    log = tmp_path / ".specguard/assumptions.jsonl"
    log.write_text(log.read_text(encoding="utf-8") + "\n   \n", encoding="utf-8")
    assert repo.list_assumptions() == tuple(items)
