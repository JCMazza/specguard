"""Hexagonal ports. Every boundary is a typing.Protocol; adapters implement them."""

from abc import abstractmethod
from collections.abc import Sequence
from typing import Protocol

from specguard.domain.models import (
    Assumption,
    CommandResult,
    LoadedSpec,
    RuleResult,
    VerificationContext,
)


class SpecRepositoryPort(Protocol):
    """Persistence for specs, the active-spec pointer, project files and assumptions."""

    @abstractmethod
    def load_active(self) -> LoadedSpec:
        """Return the active spec or raise NoActiveSpecError."""

    @abstractmethod
    def save_spec(self, spec_id: str, content: str) -> str:
        """Persist raw spec text and return its project-relative path."""

    @abstractmethod
    def set_active(self, spec_path: str) -> None:
        """Mark the spec at spec_path as the active contract."""

    @abstractmethod
    def read_file(self, rel_path: str) -> str | None:
        """Return a project file's text, or None if it is absent or unreadable."""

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
        """Execute argv and return its result; never raises for a failing command."""


class ChangeSetPort(Protocol):
    """Reports which project files changed relative to a VCS base."""

    @abstractmethod
    def changed_files(self, base_ref: str) -> tuple[str, ...]:
        """Return posix-style project-relative paths changed since base_ref."""
