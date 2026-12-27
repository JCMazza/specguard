"""Port to state that belongs to a user rather than to the repository.

Approval is a human decision, so it must not travel with a clone or be writable as a
project file. Methods are abstract so pyright accepts docstring-only bodies (see
domain/ports.py).
"""

from abc import abstractmethod
from typing import Protocol

from specguard.domain.models import ApprovalRecord


class ApprovalStorePort(Protocol):
    """One user's record for one project: the active spec and what was approved.

    Spec paths are project-relative posix paths, as in LoadedSpec.path. Every method
    raises StateError when the stored record cannot be read or written.
    """

    @abstractmethod
    def active_path(self) -> str | None:
        """Return the active spec's path, or None when no spec is active."""

    @abstractmethod
    def set_active(self, spec_path: str) -> None:
        """Make spec_path the active spec."""

    @abstractmethod
    def clear_active(self) -> None:
        """Forget the active spec; approvals are kept."""

    @abstractmethod
    def approval(self, spec_path: str) -> ApprovalRecord | None:
        """Return what was last approved for spec_path, revoked or not, or None if nothing was."""

    @abstractmethod
    def approve(self, spec_path: str, record: ApprovalRecord) -> None:
        """Record an approval for spec_path, replacing an earlier one for the same path."""

    @abstractmethod
    def revoke(self, spec_path: str) -> None:
        """Mark the approval recorded for spec_path as revoked; other approvals are kept.

        The record stays, so the files it locked can still be compared with the project.
        """
