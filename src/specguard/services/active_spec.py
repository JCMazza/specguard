"""The active spec and its approval: what use cases ask of the two persistence ports together.

The repository holds spec files; the approval store holds which one a user made active
and what they approved. These functions are the one place the two are combined.
"""

from specguard.domain.exceptions import NoActiveSpecError
from specguard.domain.models import ApprovalRecord, LoadedSpec
from specguard.domain.outside_git import outside_git
from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.state_ports import ApprovalStorePort

_NEXT_STEP = (
    'CLI: `specguard init <id> --touch <file> --intent "<behaviour>"` or '
    "`specguard use <spec file>`. MCP: call frame_task, then init_spec."
)
_NESTED = (
    ", a sub-directory of the git repository '{top}'. "
    'If the spec belongs to the whole repository, pass -C "{top}"'
)


def no_active_spec(repo: SpecRepositoryPort) -> NoActiveSpecError:
    """Build the error for a project without an active spec.

    It names the root that was searched, because the usual cause is a command run from
    the wrong directory, and the next step for a person and for an agent. Outside a git
    repository no such step would work, so that is all it says.
    """
    top = repo.enclosing_repository
    if top is None:
        return NoActiveSpecError(outside_git(repo.root))
    nested = "" if top == repo.root else _NESTED.format(top=top)
    return NoActiveSpecError(f"No active spec in project root '{repo.root}'{nested}. {_NEXT_STEP}")


def load_active_spec(repo: SpecRepositoryPort, store: ApprovalStorePort) -> LoadedSpec:
    """Load and validate the spec the store's pointer names.

    Raises:
        NoActiveSpecError: No spec has been activated.
        SpecNotFoundError: The active spec file is missing.
        SpecValidationError: The spec file is malformed or invalid.
    """
    path = store.active_path()
    if path is None:
        raise no_active_spec(repo)
    return repo.load_spec(path)


def approval_of(record: ApprovalRecord | None, loaded: LoadedSpec) -> ApprovalRecord | None:
    """Return record if it was not revoked and pins exactly the text of loaded, else None.

    A revoked approval, or one of an earlier text, approves nothing: what it locked was
    chosen by a policy the spec may no longer have.

    Args:
        record: What the store holds for the spec's path.
        loaded: The spec as it reads now.
    """
    if record is None or record.revoked or record.fingerprint != loaded.fingerprint:
        return None
    return record


def is_approved(store: ApprovalStorePort, loaded: LoadedSpec) -> bool:
    """Return True when the approval recorded for this spec's path pins exactly this text."""
    return approval_of(store.approval(loaded.path), loaded) is not None
