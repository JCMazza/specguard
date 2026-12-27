"""In-memory fake for the approval-store port. No unittest.mock."""

from specguard.domain.exceptions import StateError
from specguard.domain.models import ApprovalRecord, LoadedSpec
from tests.fakes import FakeRepository


class FakeApprovalStore:
    """Attribute-backed ApprovalStorePort: one pointer and a dict of approvals."""

    def __init__(self, active: str | None = None) -> None:
        """Start with an optional active spec path and no approvals."""
        self.active = active
        self.approvals: dict[str, ApprovalRecord] = {}

    def active_path(self) -> str | None:
        """Return the pointer."""
        return self.active

    def set_active(self, spec_path: str) -> None:
        """Move the pointer."""
        self.active = spec_path

    def clear_active(self) -> None:
        """Drop the pointer, keeping approvals."""
        self.active = None

    def approval(self, spec_path: str) -> ApprovalRecord | None:
        """Return the approval remembered for spec_path, if any."""
        return self.approvals.get(spec_path)

    def approve(self, spec_path: str, record: ApprovalRecord) -> None:
        """Remember record for spec_path."""
        self.approvals[spec_path] = record

    def revoke(self, spec_path: str) -> None:
        """Mark the approval for spec_path as revoked, if any."""
        record = self.approvals.get(spec_path)
        if record is not None:
            self.approvals[spec_path] = record.model_copy(update={"revoked": True})


class UnwritableStore(FakeApprovalStore):
    """A store that reads as empty and cannot be written, like a read-only state directory."""

    def set_active(self, spec_path: str) -> None:
        """Refuse the write."""
        raise StateError(f"cannot record {spec_path}")


def active_fakes(loaded: LoadedSpec) -> tuple[FakeRepository, FakeApprovalStore]:
    """Return a repository that serves loaded and a store whose pointer names it."""
    return FakeRepository(preloaded=loaded), FakeApprovalStore(active=loaded.path)
