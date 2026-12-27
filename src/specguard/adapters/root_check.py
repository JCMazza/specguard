"""The check made before any work in a project: its root is an existing directory."""

from pathlib import Path

from specguard.domain.exceptions import SpecGuardError
from specguard.infrastructure.state_location import display_path
from specguard.infrastructure.state_placement import ROOT_ENV


class ProjectRootError(SpecGuardError):
    """The project root is not a directory specguard can work in."""


def _resolved(root: Path) -> Path | None:
    """Return root with `~` expanded and links followed, or None when that cannot be done.

    RuntimeError is how pathlib reports a `~user` nobody has and, on Python 3.12, a
    symbolic link that leads back to itself.
    """
    try:
        return root.expanduser().resolve()
    except RuntimeError:
        return None


def existing_root(root: Path) -> Path:
    """Return the directory root resolves to, refusing a root that is not one.

    A root that does not exist would otherwise pass for an empty project: no file
    matches an idea and no spec is active. A leading `~` is expanded because no shell
    reads the JSON file that configures an MCP server.

    Raises:
        ProjectRootError: root is not an existing directory.
    """
    resolved = _resolved(root)
    if resolved is None or not resolved.is_dir():
        msg = (
            f"Project root '{display_path(resolved or root)}' is not an existing directory. "
            f"Run specguard from your project directory, pass -C <dir>, or set {ROOT_ENV}."
        )
        raise ProjectRootError(msg)
    return resolved
