"""specguard checks a coding agent's work against a contract approved before the work started."""

from importlib.metadata import PackageNotFoundError, version

UNKNOWN_VERSION = "0+unknown"


def installed_version(distribution: str = "specguard") -> str:
    """Return the installed version; running from an uninstalled source tree is not an error."""
    try:
        return version(distribution)
    except PackageNotFoundError:
        return UNKNOWN_VERSION


# Single source of truth is pyproject.toml; read it from the installed metadata.
__version__ = installed_version()
