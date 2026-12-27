"""Where per-user state may live: every platform's branch runs on whatever OS runs the suite."""

import ntpath
import posixpath
import re
from pathlib import Path

import pytest

from specguard.domain.exceptions import StateError
from specguard.infrastructure.state_location import (
    STATE_DIR_ENV,
    display_path,
    project_key,
    state_home,
)
from specguard.infrastructure.state_placement import outside_project

HOME = Path("home") / "ada"
XDG_DEFAULT = HOME / ".local" / "state" / "specguard"


@pytest.mark.parametrize("platform", ["linux", "darwin", "win32"])
def test_the_override_wins_on_every_platform(platform: str, tmp_path: Path) -> None:
    """$SPECGUARD_STATE_DIR is used as given, ahead of every platform convention."""
    env = {
        STATE_DIR_ENV: str(tmp_path / "mine"),
        "XDG_STATE_HOME": str(tmp_path / "xdg"),
        "LOCALAPPDATA": str(tmp_path / "local"),
    }
    assert state_home(platform, env, HOME) == tmp_path / "mine"


def test_an_empty_override_is_ignored() -> None:
    """An override set to the empty string falls back to the platform default."""
    assert state_home("linux", {STATE_DIR_ENV: ""}, HOME) == XDG_DEFAULT


def test_windows_uses_localappdata_then_the_profile(tmp_path: Path) -> None:
    """Windows keeps state under %LOCALAPPDATA%, or its standard place when unset or empty."""
    local = tmp_path / "Local"
    profile_default = HOME / "AppData" / "Local" / "specguard"
    assert state_home("win32", {"LOCALAPPDATA": str(local)}, HOME) == local / "specguard"
    assert state_home("win32", {}, HOME) == profile_default
    assert state_home("win32", {"LOCALAPPDATA": ""}, HOME) == profile_default


def test_macos_uses_application_support(tmp_path: Path) -> None:
    """On macOS state lives in ~/Library/Application Support; XDG variables are not consulted."""
    env = {"XDG_STATE_HOME": str(tmp_path)}
    expected = HOME / "Library" / "Application Support" / "specguard"
    assert state_home("darwin", env, HOME) == expected


@pytest.mark.parametrize("platform", ["linux", "freebsd14"])
def test_other_platforms_follow_the_xdg_state_directory(platform: str, tmp_path: Path) -> None:
    """An absolute $XDG_STATE_HOME is honoured; unset, empty or relative values are not."""
    assert state_home(platform, {"XDG_STATE_HOME": str(tmp_path)}, HOME) == tmp_path / "specguard"
    for ignored in ({}, {"XDG_STATE_HOME": ""}, {"XDG_STATE_HOME": "relative/state"}):
        assert state_home(platform, ignored, HOME) == XDG_DEFAULT


def test_project_key_is_short_stable_and_distinct_per_root() -> None:
    """A root always maps to the same 32 hex digits, and another root to different ones."""
    key = project_key(Path("work") / "app")
    assert re.fullmatch(r"[0-9a-f]{32}", key)
    assert key == project_key(Path("work") / "app")
    assert key != project_key(Path("work") / "other")


def test_project_key_folds_case_only_where_the_platform_does() -> None:
    """Windows spellings of one root share a record; on POSIX they are different directories."""
    upper, lower = Path("C:/Work/App"), Path("c:/work/app")
    assert project_key(upper, ntpath.normcase) == project_key(lower, ntpath.normcase)
    assert project_key(upper, posixpath.normcase) != project_key(lower, posixpath.normcase)


def test_display_path_escapes_only_what_cannot_be_encoded() -> None:
    """Undecodable file-name bytes (lone surrogates) become escapes; other text is kept."""
    assert display_path(Path("caf\udce9")) == "caf\\udce9"
    assert display_path(Path("café")) == "café"


@pytest.mark.parametrize("configured", ["state", "~/state", "project/state", "."])
def test_a_relative_state_directory_is_refused(tmp_path: Path, configured: str) -> None:
    """A relative directory would follow each command's working directory, so none is accepted."""
    with pytest.raises(StateError) as caught:
        outside_project(Path(configured), tmp_path.resolve())
    message = str(caught.value)
    assert message.startswith(f"State directory '{Path(configured)}' is a relative path. ")
    assert (STATE_DIR_ENV in message, "\n" in message) == (True, False)


@pytest.mark.parametrize(
    "inside", ["project", "project/.sgstate", "project/a/../b", "x/../project"]
)
def test_a_state_directory_inside_the_project_is_refused(tmp_path: Path, inside: str) -> None:
    """State under the root would arrive with a clone, however the path to it is spelled."""
    with pytest.raises(StateError, match="is inside the project root"):
        outside_project(tmp_path / inside, (tmp_path / "project").resolve())


def test_a_state_directory_beside_or_above_the_project_is_accepted(tmp_path: Path) -> None:
    """Only the project's own tree is off limits; the directory comes back as configured."""
    root = (tmp_path / "project").resolve()
    for outside in (tmp_path / "state", tmp_path / "project-state", tmp_path):
        assert outside_project(outside, root) == outside


def test_a_state_directory_linked_into_the_project_is_refused(tmp_path: Path) -> None:
    """A link is judged by where it leads, so it cannot put state back inside the project."""
    root = (tmp_path / "project").resolve()
    (root / "kept").mkdir(parents=True)
    try:
        (tmp_path / "link").symlink_to(root / "kept", target_is_directory=True)
    except OSError:  # Windows without the symlink privilege
        pytest.skip("this OS account may not create symlinks")
    with pytest.raises(StateError, match="is inside the project root"):
        outside_project(tmp_path / "link", root)
