"""Ports to the outside world: process execution and version control.

Methods are abstract so pyright accepts docstring-only bodies (see domain/ports.py).
"""

from abc import abstractmethod
from collections.abc import Sequence
from typing import Protocol

from specguard.domain.results import CommandResult, FileChange


class CommandRunnerPort(Protocol):
    """Runs an external command without a shell."""

    @abstractmethod
    def run(self, argv: Sequence[str], timeout_s: float) -> CommandResult:
        """Execute argv and capture its outcome; never raises for a failing command.

        Args:
            argv: Program followed by its arguments.
            timeout_s: Seconds before the process is killed.
        """


class ChangeSetPort(Protocol):
    """Version-control queries: resolving refs and listing changes since a base."""

    @abstractmethod
    def resolve_commit(self, ref: str) -> str:
        """Resolve a ref such as HEAD or a branch name to a full commit id.

        Raises:
            CommandExecutionError: ref does not name a commit, or the repository cannot
                be read; the message says which, and what to do about it.
        """

    @abstractmethod
    def changes_since(self, base_ref: str) -> tuple[FileChange, ...]:
        """Return every file changed since base_ref, sorted by path, with line counts.

        Paths are relative to the project root, which may be a repository subdirectory,
        and each path appears once. Covers committed, staged, unstaged and untracked
        (non-ignored) changes, including edits and deletions that index flags hide from
        the VCS's own diff. An untracked directory that is itself a repository is one
        path ending in '/', because the VCS does not list the files inside it.

        Raises:
            CommandExecutionError: base_ref does not resolve, a VCS call fails, or the
                VCS is set up to inspect a directory tree other than the project's.
        """


class RepoScannerPort(Protocol):
    """Lists the project's files so prompts can be grounded in real code."""

    @abstractmethod
    def list_files(self) -> tuple[str, ...]:
        """Return sorted project-relative file paths: tracked and untracked, never ignored."""
