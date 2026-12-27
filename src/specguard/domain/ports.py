"""Hexagonal ports: every boundary is a typing.Protocol that adapters implement.

Methods are marked abstract so pyright accepts docstring-only bodies without the
`...` placeholder that the project's anti-slop law forbids. Process, VCS and file-content
ports live in domain/system_ports.py; the per-user approval store is in domain/state_ports.py.
"""

from abc import abstractmethod
from typing import Protocol

from specguard.domain.models import Assumption, LoadedSpec
from specguard.domain.results import RuleResult, VerificationContext


class SourceReaderPort(Protocol):
    """Read-only access to project files: all that rules and framing need."""

    @abstractmethod
    def read_file(self, rel_path: str) -> str | None:
        """Read a project file as text.

        Args:
            rel_path: Project-relative path.

        Returns:
            The file's text, or None if it is absent, unreadable or outside the project.
        """

    @abstractmethod
    def read_source(self, rel_path: str, max_bytes: int) -> str | None:
        """Like read_file, but None for files over max_bytes (checked before reading)."""

    @abstractmethod
    def is_file(self, rel_path: str) -> bool:
        """Return True when rel_path names a file in the project, whether or not it can be read.

        A link that leads out of the project counts: read_file refuses it, yet it is there.
        """


class AssumptionReaderPort(Protocol):
    """Read-only access to the assumption log: all that showing its entries needs."""

    @abstractmethod
    def list_assumptions(self) -> tuple[Assumption, ...]:
        """Return all logged assumptions in the order the log holds them.

        Raises:
            SpecValidationError: The log is corrupt or cannot be read.
        """


class SpecRepositoryPort(SourceReaderPort, AssumptionReaderPort, Protocol):
    """Persistence for what lives in the project: spec files and the assumption log.

    Which spec is active, and whether it is approved, is not project content: see
    ApprovalStorePort.
    """

    @property
    @abstractmethod
    def root(self) -> str:
        """The project root this repository works in, as text for messages."""

    @property
    @abstractmethod
    def enclosing_repository(self) -> str | None:
        """The top of the git work tree that holds root, spelled like root; None outside git."""

    @abstractmethod
    def load_spec(self, spec_path: str) -> LoadedSpec:
        """Load and validate the spec at spec_path.

        Raises:
            SpecNotFoundError: The file does not exist.
            SpecValidationError: The spec is unreadable, malformed, invalid or outside the project.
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
    def discard_spec(self, spec_path: str) -> None:
        """Delete the spec file a save_spec call created, when it could not be activated."""

    @abstractmethod
    def append_assumption(self, assumption: Assumption) -> None:
        """Append an assumption to the durable log.

        Raises:
            SpecValidationError: The log is corrupt or cannot be read; nothing is written.
        """


class VerificationRulePort(Protocol):
    """Strategy interface: one independent verification gate."""

    @property
    @abstractmethod
    def rule_id(self) -> str:
        """Stable identifier shown in reports."""

    @abstractmethod
    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Evaluate this gate against the verification context."""
