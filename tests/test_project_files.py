"""Project file access: root confinement, symlinks, encodings and size limits."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.infrastructure.fs_repository import FsSpecRepository

YAML = "id: demo\ntitle: T\nintent: I\ntouches: [a.py]\n"


def test_reads_cannot_escape_root(tmp_path: Path) -> None:
    """A real file outside the root reads as unavailable, by relative and by absolute path."""
    root = tmp_path / "project"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    repo = FsSpecRepository(root)
    assert repo.read_file("../outside.txt") is None
    assert repo.read_file(str(outside)) is None


def test_spec_paths_cannot_escape_root(tmp_path: Path) -> None:
    """Loading or saving a spec through a path that leaves the root is refused by name."""
    root = tmp_path / "project"
    root.mkdir()
    (tmp_path / "outside.spec.yaml").write_text(YAML, encoding="utf-8")
    repo = FsSpecRepository(root)
    for escape in ("..", "../outside.spec.yaml"):
        with pytest.raises(SpecValidationError, match="escapes the project root"):
            repo.load_spec(escape)
    with pytest.raises(SpecValidationError, match="escapes the project root"):
        repo.save_spec("../../evil", YAML)
    assert not (tmp_path / "evil.spec.yaml").exists()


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


def test_read_source_checks_size_before_reading(tmp_path: Path) -> None:
    """Files over the byte budget come back as None; smaller ones are read."""
    (tmp_path / "big.py").write_bytes(b"x" * 101)
    (tmp_path / "ok.py").write_bytes(b"x" * 100)
    repo = FsSpecRepository(tmp_path)
    assert repo.read_source("big.py", 100) is None
    assert repo.read_source("ok.py", 100) == "x" * 100


def test_is_file_tells_a_missing_file_from_an_unreadable_one(tmp_path: Path) -> None:
    """A path that stays inside the root and names a file is one, readable or not."""
    root = tmp_path / "project"
    (root / "dir").mkdir(parents=True)
    (root / "bin.dat").write_bytes(b"\xff\xfe\x00")
    (tmp_path / "outside.txt").write_text("secret", encoding="utf-8")
    repo = FsSpecRepository(root)
    assert [repo.is_file(path) for path in ("bin.dat", "dir/../bin.dat")] == [True, True]
    assert repo.read_file("bin.dat") is None
    outside = ("../outside.txt", "dir/../../outside.txt", str(tmp_path / "outside.txt"))
    absent = ("missing.py", "dir", "", "nul\0.py", *outside)
    assert [repo.is_file(path) for path in absent] == [False] * 7


def test_symlinks_out_of_the_root_are_refused(tmp_path: Path) -> None:
    """A link pointing outside the project is never read, yet a file behind it is known to exist."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("token = 1\n", encoding="utf-8")
    root = tmp_path / "project"
    (root / "pkg").mkdir(parents=True)
    try:
        (root / "pkg" / "link.py").symlink_to(outside / "secret.py")
        (root / "linked_dir").symlink_to(outside, target_is_directory=True)
        (root / "pkg" / "dangling.py").symlink_to(outside / "missing.py")
    except OSError:  # Windows without the symlink privilege
        pytest.skip(
            "this account cannot create symlinks (on Windows, enable Developer Mode); "
            "the symlink branch of ProjectFiles.resolve stays uncovered, so the coverage gate fails"
        )
    repo = FsSpecRepository(root)
    assert repo.read_file("pkg/link.py") is None
    assert repo.read_file("linked_dir/secret.py") is None
    links = ("pkg/link.py", "linked_dir/secret.py", "pkg/dangling.py", "linked_dir")
    assert [repo.is_file(path) for path in links] == [True, True, False, False]
