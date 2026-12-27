"""Where per-user state must not live: any place where a repository could supply the record.

The default location is inside the project only when the root is one of its ancestors, in
practice the home directory or `/`, and that is nearly always a command run from the wrong
place. The refusal therefore names the root and gives that remedy first.
"""

from pathlib import Path

from specguard.domain.exceptions import StateError
from specguard.infrastructure.state_location import STATE_DIR_ENV

# Read by the composition root; defined here because the refusal names it.
ROOT_ENV = "SPECGUARD_ROOT"


def outside_project(state_dir: Path, root: Path) -> Path:
    """Return state_dir, refusing a place where a repository could supply the record.

    A relative directory is looked up under each command's working directory, and one
    inside root, the resolved project root, arrives with a clone; either way an approval
    could be shipped.

    Raises:
        StateError: state_dir is relative, or leads to a place inside root.
    """
    if not state_dir.is_absolute():
        msg = (
            f"State directory '{state_dir}' is a relative path. "
            f"Set {STATE_DIR_ENV} to an absolute directory outside the project."
        )
        raise StateError(msg)
    if state_dir.resolve().is_relative_to(root):
        msg = (
            f"State directory '{state_dir}' is inside the project root '{root}'. Run specguard "
            f"from your project directory (or pass -C <dir>, or set {ROOT_ENV} for the MCP "
            f"server), or set {STATE_DIR_ENV} to an absolute directory outside that root."
        )
        raise StateError(msg)
    return state_dir
