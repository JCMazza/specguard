"""Project file access: root confinement, symlinks, encodings and size limits."""

from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.infrastructure.foreign_paths import is_foreign
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.infrastructure.project_files import ProjectFiles

YAML = "id: demo\ntitle: T\nintent: I\ntouches: [a.py]\n"
WINDOWS_ROOTS = [PureWindowsPath("C:/Users/me/proj")]
# The root as it resolves, and as a person gave it through a link.
POSIX_ROOTS = [PurePosixPath("/srv/proj"), PurePosixPath("/home/me/proj")]
ELSEWHERE_ON_WINDOWS = [
    r"\\attacker.example\share\a.py",
    "//attacker.example/share/a.py",
    r"\\?\UNC\attacker.example\share\a.py",
    r"\\.\pipe\name",
    r"D:\proj\a.py",
    "D:a.py",
    r"\Windows\win.ini",
    "/Windows/win.ini",
    r"C:\Users\me\other\a.py",
]
INSIDE_ON_WINDOWS = ["src/a.py", r"src\a.py", "C:a.py", r"c:\users\ME\proj\a.py", "../out.txt"]
ELSEWHERE_ON_POSIX = ["/etc/hostname", "//attacker.example/share/a.py", "/srv/project/a.py"]
INSIDE_ON_POSIX = ["/srv/proj/a.py", "/home/me/proj/a.py", "a/../../out.txt", r"\\host\s\a.py"]
ANCHORS = [
    (WINDOWS_ROOTS, ELSEWHERE_ON_WINDOWS, True),
    (WINDOWS_ROOTS, INSIDE_ON_WINDOWS, False),
    (POSIX_ROOTS, ELSEWHERE_ON_POSIX, True),
    (POSIX_ROOTS, INSIDE_ON_POSIX, False),
]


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


def test_read_source_checks_size_before_reading(tmp_path: Path) -> None:
    """Files over the byte budget come back as None; smaller ones are read."""
    (tmp_path / "big.py").write_bytes(b"x" * 101)
    (tmp_path / "ok.py").write_bytes(b"x" * 100)
    repo = FsSpecRepository(tmp_path)
    assert repo.read_source("big.py", 100) is None
    assert repo.read_source("ok.py", 100) == "x" * 100


def test_symlinks_out_of_the_root_are_refused(tmp_path: Path) -> None:
    """A symlinked file or directory pointing outside the project reads as unavailable."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("token = 1\n", encoding="utf-8")
    root = tmp_path / "project"
    (root / "pkg").mkdir(parents=True)
    try:
        (root / "pkg" / "link.py").symlink_to(outside / "secret.py")
        (root / "linked_dir").symlink_to(outside, target_is_directory=True)
    except OSError:  # Windows without the symlink privilege
        pytest.skip("this OS account may not create symlinks")
    repo = FsSpecRepository(root)
    assert repo.read_file("pkg/link.py") is None
    assert repo.read_file("linked_dir/secret.py") is None
    assert repo.read_file("pkg/..") is None


@pytest.mark.parametrize(("roots", "paths", "foreign"), ANCHORS)
def test_a_path_is_foreign_when_its_text_anchors_it_outside_every_spelling_of_the_root(
    roots: list[PurePath], paths: list[str], foreign: bool
) -> None:
    """A share, a device, another drive or folder is foreign; a relative path never is."""
    assert [path for path in paths if is_foreign(roots, path) is not foreign] == []


def test_a_foreign_path_is_refused_before_the_filesystem_is_asked(tmp_path: Path) -> None:
    """Asking about a path with a NUL in it raises ValueError; the refusal comes first."""
    with pytest.raises(SpecValidationError, match="escapes the project root"):
        ProjectFiles(tmp_path).resolve("/outside\x00/a.py")


def test_an_absolute_path_inside_the_project_resolves_like_a_relative_one(tmp_path: Path) -> None:
    """Spelled through the root as given, even when that is a link to the real directory."""
    real = tmp_path / "real"
    real.mkdir()
    assert ProjectFiles(real).relative(str(real / "pkg" / "a.py")) == "pkg/a.py"
    try:
        (tmp_path / "alias").symlink_to(real, target_is_directory=True)
    except OSError:  # Windows without the symlink privilege
        pytest.skip("this OS account may not create symlinks")
    alias = tmp_path / "alias"
    assert ProjectFiles(alias).relative(str(alias / "pkg" / "a.py")) == "pkg/a.py"
