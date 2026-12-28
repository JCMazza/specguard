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

        No command from the repository's own configuration is run. A file that needs one
        to be compared, and a new file that private settings hide from the VCS, is
        listed and says so (see FileChange).

        Raises:
            CommandExecutionError: base_ref does not resolve, a VCS call fails, or the
                VCS is set up to inspect a directory tree other than the project's.
        """

    @abstractmethod
    def is_directory(self, rel_path: str) -> bool:
        """Return True for a directory whose files the VCS lists one by one.

        A submodule is one path to the VCS, and so is a link to a directory: either can be
        reported as changed, and neither is a directory here.
        """


class BaseReaderPort(Protocol):
    """Reads project files as a commit holds them, to compare the working tree with."""

    @abstractmethod
    def read_at(self, commit: str, rel_path: str) -> str | None:
        """Return the text of rel_path at commit.

        None means the commit has no such file, so there is nothing to compare with.

        Raises:
            CommandExecutionError: The VCS call fails in any other way.
        """


class RepoScannerPort(Protocol):
    """Lists the project's files so prompts can be grounded in real code."""

    @abstractmethod
    def list_files(self) -> tuple[str, ...]:
        """Return sorted project-relative file paths: tracked and untracked, never ignored."""


class FileDigestPort(Protocol):
    """Fingerprints what a project path holds, so that any change to it shows."""

    @abstractmethod
    def digest(self, rel_path: str) -> str | None:
        """Return a SHA-256 for what is at rel_path, or None only when nothing is there.

        A file is hashed by its bytes, whatever they encode. A path that exists but has
        no content to read inside the project (a directory, a link leading out of it)
        still gets a digest, so it can never be missing from a snapshot.
        """

    @abstractmethod
    def stamp(self, rel_path: str) -> str:
        """Return a value that changes when rel_path is written, even to the same bytes."""


class LockedFilesPort(Protocol):
    """Pins the files a spec locks, so that a later change to any of them shows."""

    @abstractmethod
    def snapshot(self, patterns: Sequence[str]) -> tuple[LockedFile, ...]:
        """Return each project file matching patterns with its content hash, sorted by path.

        Args:
            patterns: The spec's Policy.locked_patterns.
        """
