"""Executable lookup: absolute PATH entries only, with Windows PATHEXT handling."""

import os
import sys
from pathlib import Path

import pytest

from specguard.infrastructure.executables import find_executable, resolve_program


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


def test_resolve_program_keeps_explicit_paths_and_searches_bare_names() -> None:
    """Paths with a directory part are used as given; bare names come from PATH."""
    assert resolve_program("./scripts/check.sh") == "./scripts/check.sh"
    assert resolve_program(Path(sys.executable).name) is not None
    assert resolve_program("definitely-not-a-real-binary-xyz") is None
