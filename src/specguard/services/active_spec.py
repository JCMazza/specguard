"""The active spec and its approval: what use cases ask of the two persistence ports together.

The repository holds spec files; the approval store holds which one a user made active
and what they approved. These functions are the one place the two are combined.
"""

from specguard.domain.exceptions import NoActiveSpecError
from specguard.domain.models import LoadedSpec
from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.state_ports import ApprovalStorePort


def load_active_spec(repo: SpecRepositoryPort, store: ApprovalStorePort) -> LoadedSpec:
    """Load and validate the spec the store's pointer names.

    Raises:
        NoActiveSpecError: No spec has been activated.
        SpecNotFoundError: The active spec file is missing.
        SpecValidationError: The spec file is malformed or invalid.
    """
    path = store.active_path()
    if path is None:
        msg = "No active spec. Run `specguard init <id>` first."
        raise NoActiveSpecError(msg)
    return repo.load_spec(path)


def is_approved(store: ApprovalStorePort, loaded: LoadedSpec) -> bool:
    """Return True when the approval recorded for this spec's path pins exactly this text."""
    record = store.approval(loaded.path)
    return record is not None and record.fingerprint == loaded.fingerprint
