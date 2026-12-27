"""Ports to the outside world: process execution, version control and file content.

Methods are abstract so pyright accepts docstring-only bodies (see domain/ports.py).
"""

from abc import abstractmethod
from collections.abc import Sequence
from typing import Protocol

from specguard.domain.models import LockedFile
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
            CommandExecutionError: ref does not name a commit (e.g. no commits yet).
        """

    @abstractmethod
    def changes_since(self, base_ref: str) -> tuple[FileChange, ...]:
        """Return every file changed since base_ref, sorted by path, with line counts.

        Paths are relative to the project root, which may be a repository subdirectory.
        Covers committed, staged, unstaged and untracked (non-ignored) changes.

        Raises:
            CommandExecutionError: base_ref does not resolve or the VCS call fails.
        """


class BaseReaderPort(Protocol):
    """Reads project files as a commit holds them, to compare the working tree with."""

    @abstractmethod
    def read_at(self, commit: str, rel_path: str) -> str | None:
        """Return the text of rel_path at commit.

        None means there is nothing to compare with: the commit has no such file, or the
        file is too large to hold.
        """


class RepoScannerPort(Protocol):
    """Lists the project's files so prompts can be grounded in real code."""

    @abstractmethod
    def list_files(self) -> tuple[str, ...]:
        """Return sorted project-relative paths: tracked and untracked, never ignored ones."""


class FileDigestPort(Protocol):
    """Fingerprints what a project path holds, so that any change to it shows."""

    @abstractmethod
    def digest(self, rel_path: str) -> str | None:
        """Return a SHA-256 for what is at rel_path, or None only when nothing is there.

        A file is hashed by its bytes, whatever they encode. A path that exists but has
        no content to read inside the project (a directory, a link leading out of it)
        still gets a digest, so it can never be missing from a snapshot.
        """


class LockedFilesPort(Protocol):
    """Pins the files a spec locks, so that a later change to any of them shows."""

    @abstractmethod
    def snapshot(self, patterns: Sequence[str]) -> tuple[LockedFile, ...]:
        """Return each project file matching patterns with its content hash, sorted by path.

        Args:
            patterns: The spec's Policy.locked_patterns.
        """
