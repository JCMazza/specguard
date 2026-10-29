"""Integration tests for FsSpecRepository on a real temporary filesystem."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from specguard.domain.exceptions import (
    NoActiveSpecError,
    SpecNotFoundError,
    SpecValidationError,
)
from specguard.domain.models import Assumption
from specguard.infrastructure.fs_repository import FsSpecRepository

YAML = "id: demo\ntitle: T\nintent: I\ntouches: [a.py]\n"


def test_save_activate_and_load_round_trip(tmp_path: Path) -> None:
    """A saved spec can be activated and loaded with its path and raw line count."""
    repo = FsSpecRepository(tmp_path)
    path = repo.save_spec("demo", YAML)
    repo.set_active(path)
    loaded = repo.load_active()
    assert path == "specs/demo.spec.yaml"
    assert (loaded.spec.id, loaded.path, loaded.line_count) == ("demo", path, 4)
    assert (tmp_path / ".specguard" / "active").read_text(encoding="utf-8") == f"{path}\n"


def test_loads_hand_written_toml_spec(tmp_path: Path) -> None:
    """Hand-written TOML specs anywhere in the project can be activated."""
    (tmp_path / "x.spec.toml").write_text(
        'id = "t"\ntitle = "T"\nintent = "I"\ntouches = ["a"]\n', encoding="utf-8"
    )
    repo = FsSpecRepository(tmp_path)
    repo.set_active("x.spec.toml")
    assert repo.load_active().spec.id == "t"


def test_save_refuses_overwrite(tmp_path: Path) -> None:
    """Saving an existing id fails and leaves the original content intact."""
    repo = FsSpecRepository(tmp_path)
    repo.save_spec("demo", YAML)
    with pytest.raises(SpecValidationError, match="already exists"):
        repo.save_spec("demo", "changed")
    assert (tmp_path / "specs/demo.spec.yaml").read_text(encoding="utf-8") == YAML


def test_load_without_active_pointer(tmp_path: Path) -> None:
    """A fresh project has no active spec."""
    with pytest.raises(NoActiveSpecError):
        FsSpecRepository(tmp_path).load_active()


def test_load_when_active_spec_was_deleted(tmp_path: Path) -> None:
    """A dangling active pointer is reported as a missing spec."""
    repo = FsSpecRepository(tmp_path)
    repo.set_active(repo.save_spec("demo", YAML))
    (tmp_path / "specs/demo.spec.yaml").unlink()
    with pytest.raises(SpecNotFoundError, match="does not exist"):
        repo.load_active()


def test_set_active_requires_existing_file(tmp_path: Path) -> None:
    """Activating a missing file fails."""
    with pytest.raises(SpecNotFoundError):
        FsSpecRepository(tmp_path).set_active("specs/nope.spec.yaml")


@pytest.mark.parametrize("escape", ["../outside.txt", "/etc/hostname"])
def test_paths_cannot_escape_root(tmp_path: Path, escape: str) -> None:
    """Relative and absolute escapes are refused for both reads and writes."""
    root = tmp_path / "project"
    root.mkdir()
    (tmp_path / "outside.txt").write_text("secret", encoding="utf-8")
    repo = FsSpecRepository(root)
    assert repo.read_file(escape) is None
    with pytest.raises(SpecValidationError, match="escapes the project root"):
        repo.save_spec("../../evil", YAML)


def test_read_file_strips_a_byte_order_mark(tmp_path: Path) -> None:
    """Files saved with a UTF-8 BOM read as plain text (so Python sources still parse)."""
    (tmp_path / "bom.py").write_bytes(b"\xef\xbb\xbfx = 1\n")
    assert FsSpecRepository(tmp_path).read_file("bom.py") == "x = 1\n"


def test_read_file_handles_missing_directory_and_binary(tmp_path: Path) -> None:
    """Missing files, directories and non-UTF-8 files all read as None."""
    (tmp_path / "bin.dat").write_bytes(b"\xff\xfe\x00")
    (tmp_path / "dir").mkdir()
    repo = FsSpecRepository(tmp_path)
    assert repo.read_file("missing.py") is None
    assert repo.read_file("dir") is None
    assert repo.read_file("bin.dat") is None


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
