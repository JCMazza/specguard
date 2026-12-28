"""Approval of a contract: what a person is shown first, and the record of their answer."""

from dataclasses import dataclass

from specguard.domain.conventions import STATE_DIR
from specguard.domain.locked_changes import LockedChange, locked_changes
from specguard.domain.models import ApprovalRecord, LoadedSpec, LockedFile
from specguard.domain.ports import AssumptionReaderPort, SpecRepositoryPort
from specguard.domain.spec_status import SpecStatus
from specguard.domain.state_ports import ApprovalStorePort
from specguard.domain.system_ports import ChangeSetPort, LockedFilesPort
from specguard.services.active_spec import is_approved
from specguard.services.base_standing import base_standing
from specguard.services.hidden_files import HiddenFile, hidden_files
from specguard.services.placement_service import nested_directory
from specguard.services.spec_assumptions import SpecAssumptions, assumptions_of
from specguard.services.spec_status import spec_status

# Where specguard 0.3 kept the approved fingerprint, inside the repository.
LEGACY_APPROVAL_FILE = f"{STATE_DIR}/approved"


@dataclass(frozen=True, kw_only=True)
class SpecReview:
    """Everything the review panel prints, decided before any formatting.

    Attributes:
        loaded: The spec under review, exactly as read from disk.
        approved: Whether the user's record approves this exact text.
        base_is_head: Whether the spec's base commit is the commit checked out now. When
            it is not, changes made before this task also count as the task's diff.
        base_problem: Why the base commit cannot be found, as `check` will say it, or None.
        legacy_approval_file: Whether the project still carries a 0.3 approval file,
            which no longer approves anything.
        locked: The files matching the spec's locked patterns as they are now; approving
            this review pins exactly these.
        locked_changes: How `locked` differs from what the user's last approval for
            this spec path pinned, whichever text it approved; empty without one.
        hidden: The files hidden from git now, which will not count as changes.
        logged: What the agent has logged against the spec. An approval does not cover
            it; it is shown so that the person reads the guesses before deciding.
    """

    loaded: LoadedSpec
    approved: bool
    base_is_head: bool
    base_problem: str | None = None
    legacy_approval_file: bool
    locked: tuple[LockedFile, ...]
    locked_changes: tuple[LockedChange, ...] = ()
    hidden: tuple[HiddenFile, ...] = ()
    logged: SpecAssumptions


class ApprovalService:
    """Reviews specs and records approvals; nothing else in specguard approves a spec.

    All I/O goes through the injected ports.
    """

    def __init__(
        self,
        files: SpecRepositoryPort,
        store: ApprovalStorePort,
        changes: ChangeSetPort,
        locked: LockedFilesPort,
        log: AssumptionReaderPort,
    ) -> None:
        """Create the service.

        Args:
            files: The project: its root, and whether it holds a legacy approval file.
            store: The user's approvals.
            changes: Resolves the spec's base and HEAD to commits.
            locked: Takes the snapshot of the files a spec locks.
            log: The assumption log, read for what a review and a status show of it.
        """
        self._files = files
        self._store = store
        self._changes = changes
        self._locked = locked
        self._log = log

    def review(self, loaded: LoadedSpec) -> SpecReview:
        """Return what a person must see to judge loaded: its text and its standing."""
        locked = self._locked.snapshot(loaded.spec.policy.locked_patterns)
        last = self._store.approval(loaded.path)
        base = base_standing(self._changes, loaded.spec.base_ref)
        return SpecReview(
            loaded=loaded,
            approved=is_approved(self._store, loaded),
            base_is_head=base.is_head,
            base_problem=base.problem,
            legacy_approval_file=self._files.is_file(LEGACY_APPROVAL_FILE),
            locked=locked,
            locked_changes=locked_changes(last.locked, locked) if last is not None else (),
            hidden=hidden_files(self._changes, loaded.spec.base_ref),
            logged=assumptions_of(self._log, loaded.spec.id),
        )

    def status(self, loaded: LoadedSpec) -> SpecStatus:
        """Return what an agent may know about loaded: contract, standing, next step, its log."""
        return spec_status(
            loaded,
            approved=is_approved(self._store, loaded),
            logged=assumptions_of(self._log, loaded.spec.id),
            directory=nested_directory(self._files),
        )

    def approve(self, review: SpecReview) -> None:
        """Record that the user approved exactly the text and the files that were reviewed.

        Taking the review (not re-reading the files) means an edit made between review
        and approval is never approved by accident. Approvals are kept per spec path,
        so approving one spec leaves every other approval in place.
        """
        loaded = review.loaded
        hidden = tuple(file.pin for file in review.hidden)
        record = ApprovalRecord(fingerprint=loaded.fingerprint, locked=review.locked, hidden=hidden)
        self._store.approve(loaded.path, record)
