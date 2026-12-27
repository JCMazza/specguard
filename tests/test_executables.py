"""Executable lookup: absolute PATH entries only, with Windows PATHEXT handling."""

import os
import sys
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

import pytest

from specguard.infrastructure.executables import find_executable, resolve_program

POSIX_ROOT = PurePosixPath("/work/proj")
WINDOWS_ROOT = PureWindowsPath("C:/work/proj")


def _tool(directory: Path, name: str, *, executable: bool = True) -> Path:
    """Create a dummy program file in directory."""
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name
    target.write_text("#!/bin/sh\n", encoding="utf-8")
    target.chmod(0o755 if executable else 0o644)
    return target


def test_finds_program_on_absolute_path_entries(tmp_path: Path) -> None:
    """The first absolute PATH entry holding the program wins."""
    first, second = tmp_path / "a", tmp_path / "b"
    _tool(second, "tool")
    path_env = os.pathsep.join([str(first), str(second)])
    assert find_executable("tool", path_env, None) == str(second / "tool")


def test_never_searches_cwd_or_relative_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A program planted in the working directory or a relative PATH entry is ignored."""
    monkeypatch.chdir(tmp_path)
    _tool(tmp_path, "git")
    _tool(tmp_path / "bin", "git")
    assert find_executable("git", os.pathsep.join(["", ".", "bin"]), None) is None


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no execute permission bit")
def test_skips_files_without_execute_permission(tmp_path: Path) -> None:
    """A non-executable file with the right name is not a program."""
    _tool(tmp_path, "tool", executable=False)
    assert find_executable("tool", str(tmp_path), None) is None


def test_windows_pathext_suffixes(tmp_path: Path) -> None:
    """With PATHEXT, bare names gain each suffix; names with a known suffix are used as-is."""
    _tool(tmp_path, "git.BAT")
    _tool(tmp_path, "tool.exe")
    assert find_executable("git", str(tmp_path), ".COM;.EXE;.BAT;") == str(tmp_path / "git.BAT")
    assert find_executable("tool.exe", str(tmp_path), ".EXE") == str(tmp_path / "tool.exe")


def test_windows_lookup_survives_an_unset_or_empty_pathext(tmp_path: Path) -> None:
    """Without usable PATHEXT suffixes the Windows defaults apply; a given list is honoured."""
    _tool(tmp_path, "tool.EXE")
    path = {"PATH": str(tmp_path)}
    for pathext in ({}, {"PATHEXT": ""}, {"PATHEXT": ";"}):
        assert resolve_program("tool", WINDOWS_ROOT, {**path, **pathext}) == str(
            tmp_path / "tool.EXE"
        )
    assert resolve_program("tool", WINDOWS_ROOT, {**path, "PATHEXT": ".BAT"}) is None
    assert find_executable("tool", str(tmp_path), "") == str(tmp_path / "tool.EXE")


@pytest.mark.parametrize(
    ("program", "root", "resolved"),
    [
        ("scripts/check.sh", POSIX_ROOT, "/work/proj/scripts/check.sh"),
        ("./check.sh", POSIX_ROOT, "/work/proj/check.sh"),
        ("/opt/tool", POSIX_ROOT, "/opt/tool"),
        ("scripts\\check.bat", WINDOWS_ROOT, "C:\\work\\proj\\scripts\\check.bat"),
        (".venv/Scripts/python.exe", WINDOWS_ROOT, "C:\\work\\proj\\.venv\\Scripts\\python.exe"),
        ("D:\\tools\\tool.exe", WINDOWS_ROOT, "D:\\tools\\tool.exe"),
    ],
)
def test_program_with_a_directory_part_resolves_against_the_root(
    program: str, root: PurePath, resolved: str
) -> None:
    """A relative program path is joined to the project root; an absolute one is kept."""
    assert resolve_program(program, root, {}) == resolved


def test_bare_names_are_searched_on_the_path_of_the_given_environment(tmp_path: Path) -> None:
    """Only a name without a directory part is looked up, and only on the PATH passed in."""
    _tool(tmp_path, "tool")
    path = {"PATH": str(tmp_path)}
    assert resolve_program("tool", POSIX_ROOT, path) == str(tmp_path / "tool")
    assert resolve_program("tool", POSIX_ROOT, {}) is None
    # A backslash separates directories on Windows only; elsewhere it is part of a name.
    assert resolve_program("bin\\tool", POSIX_ROOT, path) is None


def test_the_running_interpreter_resolves_from_the_real_environment() -> None:
    """The lookup works against this process's own PATH and working directory."""
    assert resolve_program(Path(sys.executable).name, Path.cwd(), os.environ) is not None
    assert resolve_program("definitely-not-a-real-binary-xyz", Path.cwd(), os.environ) is None
