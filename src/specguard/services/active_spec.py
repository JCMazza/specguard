"""The active spec and its approval: what use cases ask of the two persistence ports together.

The repository holds spec files; the approval store holds which one a user made active
and what they approved. These functions are the one place the two are combined.
"""

from specguard.domain.exceptions import NoActiveSpecError
from specguard.domain.models import ApprovalRecord, LoadedSpec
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
_OUTSIDE_GIT = (
    "Project root '{root}' is not in a git repository, and specguard checks work against a "
    "commit. Run it in your repository or pass -C <repository>; for a new project, run "
    "`git init` and make a first commit."
)


def no_active_spec(repo: SpecRepositoryPort) -> NoActiveSpecError:
    """Build the error for a project without an active spec.

    It names the root that was searched, because the usual cause is a command run from
    the wrong directory, and the next step for a person and for an agent. Outside a git
    repository no such step would work, so that is all it says.
    """
    top = repo.enclosing_repository
    if top is None:
        return NoActiveSpecError(_OUTSIDE_GIT.format(root=repo.root))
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


def _approves(record: ApprovalRecord, loaded: LoadedSpec) -> bool:
    """Return True when record was not revoked and pins exactly the text of loaded."""
    return not record.revoked and record.fingerprint == loaded.fingerprint


def approval_of(store: ApprovalStorePort, loaded: LoadedSpec) -> ApprovalRecord | None:
    """Return the approval recorded for this spec's path if it pins exactly this text.

    A revoked approval, or one of an earlier text, approves nothing, so it is not
    returned: what it locked was chosen by a policy the spec may no longer have.
    """
    record = store.approval(loaded.path)
    return record if record is not None and _approves(record, loaded) else None


def earlier_approval(store: ApprovalStorePort, loaded: LoadedSpec) -> ApprovalRecord | None:
    """Return the approval recorded for this spec's path if it does not approve this text.

    It was revoked or pins another text. It approves nothing, but the files it locked
    are the last ones a person saw, so a change to them can still be named while the
    spec waits for its next approval.
    """
    record = store.approval(loaded.path)
    return record if record is not None and not _approves(record, loaded) else None


def is_approved(store: ApprovalStorePort, loaded: LoadedSpec) -> bool:
    """Return True when the approval recorded for this spec's path pins exactly this text."""
    return approval_of(store, loaded) is not None
