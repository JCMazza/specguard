"""The check made before any work in a project: its root is an existing directory."""

from collections.abc import Mapping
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


def working_directory(env: Mapping[str, str], physical: Path) -> Path:
    """Return the working directory as the shell spells it, when $PWD still names it.

    A shell that entered the project through a link keeps the link in $PWD, and a person
    builds absolute paths from that spelling. The variable is inherited, so it is believed
    only while it is absolute and names the very directory physical is.

    Args:
        env: The process environment.
        physical: The working directory as the OS reports it, links followed.
    """
    logical = Path(env.get("PWD", ""))
    try:
        return logical if logical.is_absolute() and logical.samefile(physical) else physical
    except OSError:
        return physical


def existing_root(root: Path) -> Path:
    """Return root with `~` expanded, refusing one that does not lead to a directory.

    Links are followed for the check only: the root is handed on as it was spelled, since
    paths given later may be spelled the same way.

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
    return root.expanduser()
