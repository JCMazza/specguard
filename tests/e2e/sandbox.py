"""One test's world: a project directory, the state kept outside it, and their environment."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

# What the shell that runs the suite has set must not decide what the programs do or
# print: their own settings, the repository of a git hook, forced colours, a fixed width.
NOT_INHERITED = ("SPECGUARD_", "FASTMCP_", "GIT_", "FORCE_COLOR", "CLICOLOR", "COLUMNS")
COMMITTER = {
    "GIT_AUTHOR_NAME": "A Person",
    "GIT_AUTHOR_EMAIL": "person@example.com",
    "GIT_COMMITTER_NAME": "A Person",
    "GIT_COMMITTER_EMAIL": "person@example.com",
}


@dataclass(frozen=True)
class Sandbox:
    """Where one test's programs work, all of it inside that test's temporary directory.

    Attributes:
        root: The temporary directory. Git looks no higher than this for a repository.
        project: The project root. A test decides whether it becomes a git repository.
        state: Where specguard keeps the person's approvals, outside the project.
    """

    root: Path
    project: Path
    state: Path


def new_sandbox(root: Path) -> Sandbox:
    """Create an empty project directory and an empty git configuration under root."""
    sandbox = Sandbox(root=root, project=root / "project", state=root / "state")
    sandbox.project.mkdir()
    (root / "gitconfig").touch()
    return sandbox


def environment(sandbox: Sandbox) -> dict[str, str]:
    """Return the environment every program of a journey is started with.

    PATH begins with the suite's own interpreter, so a contract's command can name it.
    Git reads no configuration but the sandbox's empty file: a signing key, a commit
    template or a global ignore file of whoever runs the suite would change the outcome.
    """
    kept = {key: value for key, value in os.environ.items() if not key.startswith(NOT_INHERITED)}
    ours = {
        "PATH": os.pathsep.join([str(Path(sys.executable).parent), kept.get("PATH", "")]),
        "PYTHONIOENCODING": "utf-8",
        "SPECGUARD_STATE_DIR": str(sandbox.state),
        "GIT_CONFIG_GLOBAL": str(sandbox.root / "gitconfig"),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CEILING_DIRECTORIES": str(sandbox.root),
    }
    return kept | COMMITTER | ours
