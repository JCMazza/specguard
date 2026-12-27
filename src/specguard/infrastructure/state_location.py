"""Where per-user state lives and what its record is called.

The platform, environment and home directory are arguments, so every platform's branch
is exercised on whichever OS runs the tests.
"""

import hashlib
import os
from collections.abc import Callable, Mapping
from pathlib import Path

STATE_DIR_ENV = "SPECGUARD_STATE_DIR"
APP_DIR = "specguard"
KEY_LENGTH = 32

Environment = Mapping[str, str]


def _windows_base(env: Environment, home: Path) -> Path:
    """Return %LOCALAPPDATA%, or its standard location when the variable is unset."""
    local = env.get("LOCALAPPDATA")
    return Path(local) if local else home / "AppData" / "Local"


def _macos_base(_env: Environment, home: Path) -> Path:
    """Return ~/Library/Application Support; macOS has no variable that relocates it."""
    return home / "Library" / "Application Support"


def _xdg_base(env: Environment, home: Path) -> Path:
    """Return $XDG_STATE_HOME, or ~/.local/state.

    The XDG Base Directory specification declares a relative value invalid, so only an
    absolute one is honoured.
    """
    configured = Path(env.get("XDG_STATE_HOME", ""))
    return configured if configured.is_absolute() else home / ".local" / "state"


# Keyed by sys.platform; every other platform follows the XDG convention.
_BASES: Mapping[str, Callable[[Environment, Path], Path]] = {
    "win32": _windows_base,
    "darwin": _macos_base,
}


def state_home(platform: str, env: Environment, home: Path) -> Path:
    """Return the directory that holds specguard's per-user state.

    Args:
        platform: The machine's sys.platform.
        env: Its environment variables.
        home: The user's home directory.

    Returns:
        $SPECGUARD_STATE_DIR when it is set and non-empty; otherwise the `specguard`
        directory under the platform's per-user data location.
    """
    override = env.get(STATE_DIR_ENV)
    if override:
        return Path(override)
    return _BASES.get(platform, _xdg_base)(env, home) / APP_DIR


def project_key(root: Path, normcase: Callable[[str], str] = os.path.normcase) -> str:
    """Name a project's record after its root: the first 32 hex digits of a SHA-256.

    Args:
        root: Resolved project root.
        normcase: Folds a path the way the platform compares paths, so that on Windows
            every spelling of one root finds the same record.
    """
    folded = normcase(str(root))
    return hashlib.sha256(os.fsencode(folded)).hexdigest()[:KEY_LENGTH]


def display_path(path: Path) -> str:
    """Return path as text that always encodes as UTF-8, for records people read.

    POSIX file names are bytes; those that are not UTF-8 reach Python as lone surrogates,
    which JSON cannot carry, so they are written as backslash escapes.
    """
    return str(path).encode("utf-8", "backslashreplace").decode("utf-8")
