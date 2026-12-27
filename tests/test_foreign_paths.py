"""Paths anchored outside the project: told by their text, refused before any lookup."""

from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.infrastructure.foreign_paths import is_foreign
from specguard.infrastructure.project_files import ProjectFiles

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
