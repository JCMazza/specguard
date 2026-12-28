"""The files that decide what a check command runs, whatever the tests themselves say.

A pytest.ini with `addopts = --collect-only` makes `pytest` exit 0 without running a test,
and a locked test is of no use when the runner is told to skip it.
"""

import posixpath
from fnmatch import fnmatchcase

# Matched by file name in any directory: runners read these from the project root, from the
# directory of a test, or from any directory between the two.
_NAMES = (
    *("conftest.py", "pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml"),
    *("tox.ini", "setup.cfg", "pyproject.toml"),
    *("package.json", ".npmrc", "jest.config.*", ".mocharc.*"),
    # Vitest falls back to Vite's own configuration.
    *("vitest.config.*", "vitest.workspace.*", "vite.config.*"),
    # A target in Cargo.toml can set `test = false`, and a build script can edit a test.
    *("cargo.toml", "build.rs"),
    *("makefile", "gnumakefile"),
)
# Names that mean this only in their own directory.
_PATHS = (".cargo/config.toml", ".cargo/config")


def steered_folder(path: str) -> str:
    """Return the folder path takes effect in: its own, or the one that holds its .cargo."""
    return f"/{posixpath.dirname(path)}".removesuffix("/.cargo").removeprefix("/")


def steers_checks(path: str) -> bool:
    """Return True for a file that a test runner or build tool reads to decide what to run.

    Letter case is ignored, because a file system that ignores it opens Pytest.ini for
    pytest.ini.

    Args:
        path: A file as git reports it.
    """
    lowered = path.lower()
    name = posixpath.basename(lowered)
    return any(fnmatchcase(name, pattern) for pattern in _NAMES) or f"/{lowered}".endswith(
        tuple(f"/{known}" for known in _PATHS)
    )
