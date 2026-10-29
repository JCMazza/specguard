"""Hexagonal ports: every boundary is a typing.Protocol that adapters implement.

Methods are marked abstract so pyright accepts docstring-only bodies without the
`...` placeholder that the project's anti-slop law forbids.
"""

from abc import abstractmethod
from collections.abc import Sequence
from typing import Protocol

from specguard.domain.models import Assumption, LoadedSpec
from specguard.domain.results import CommandResult, FileChange, RuleResult, VerificationContext


class SpecRepositoryPort(Protocol):
    """Persistence for specs, the active-spec pointer, project files and assumptions."""

    @abstractmethod
    def load_active(self) -> LoadedSpec:
        """Load and validate the active spec.

        Raises:
            NoActiveSpecError: No spec has been activated.
            SpecNotFoundError: The active spec file is missing.
            SpecValidationError: The spec file is malformed or invalid.
        """

    @abstractmethod
    def save_spec(self, spec_id: str, content: str) -> str:
        """Persist raw spec text without overwriting an existing spec.

        Args:
            spec_id: Slug used to name the file.
            content: Raw spec text.

        Returns:
            The project-relative path the spec was written to.
        """

    @abstractmethod
    def set_active(self, spec_path: str) -> None:
        """Mark the existing spec at project-relative spec_path as the active contract."""

    @abstractmethod
    def read_file(self, rel_path: str) -> str | None:
        """Read a project file as text.

        Args:
            rel_path: Project-relative path.

        Returns:
            The file's text, or None if it is absent, unreadable or outside the project.
        """

    @abstractmethod
    def append_assumption(self, assumption: Assumption) -> None:
        """Append an assumption to the durable log."""

    @abstractmethod
    def list_assumptions(self) -> tuple[Assumption, ...]:
        """Return all logged assumptions in insertion order."""


class VerificationRulePort(Protocol):
    """Strategy interface: one independent verification gate."""

    @property
    @abstractmethod
    def rule_id(self) -> str:
        """Stable identifier shown in reports."""

    @abstractmethod
    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Evaluate this gate against the verification context."""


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

        Covers committed, staged, unstaged and untracked (non-ignored) changes.

        Raises:
            CommandExecutionError: base_ref does not resolve or the VCS call fails.
        """


class RepoScannerPort(Protocol):
    """Lists the project's files so prompts can be grounded in real code."""

    @abstractmethod
    def list_tracked_files(self) -> tuple[str, ...]:
        """Return sorted posix-style project-relative paths, excluding ignored files."""
