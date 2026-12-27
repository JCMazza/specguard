"""Spec lifecycle use cases: create, activate and inspect atomic contracts."""

import logging

from specguard.domain.exceptions import SpecValidationError, StateError
from specguard.domain.models import MAX_SPEC_LINES, ApprovalRecord, LoadedSpec
from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.state_ports import ApprovalStorePort
from specguard.domain.system_ports import ChangeSetPort
from specguard.services.active_spec import is_approved, load_active_spec
from specguard.services.spec_draft import SpecDraft
from specguard.services.spec_template import render_spec_yaml

logger = logging.getLogger(__name__)


class SpecService:
    """Creates and activates specs. All I/O goes through the injected ports."""

    def __init__(
        self,
        repo: SpecRepositoryPort,
        store: ApprovalStorePort,
        changes: ChangeSetPort,
        max_lines: int = MAX_SPEC_LINES,
    ) -> None:
        """Create the service.

        Args:
            repo: Spec files in the project.
            store: The user's active-spec pointer and approvals.
            changes: Resolves the starting commit recorded as base_ref.
            max_lines: Line budget enforced when a spec is created or activated.
        """
        self._repo = repo
        self._store = store
        self._changes = changes
        self._max_lines = max_lines

    def init_spec(self, draft: SpecDraft, *, approve: bool) -> LoadedSpec:
        """Write a starter spec from draft, pinned to its base commit, and activate it.

        Args:
            draft: What to create.
            approve: True only when a human asked for it (CLI). Specs proposed by an
                agent stay unapproved until a human runs `specguard approve`.

        Raises:
            SpecValidationError: Invalid draft, over budget, or the spec already exists.
            CommandExecutionError: draft.base does not resolve to a commit.
            StateError: The user's state cannot be read or written; no spec file is left.
        """
        spec = draft.to_spec()
        # Pin the sha now: if the agent later commits its work, HEAD moves but the
        # recorded base does not, so the gates still see every change.
        spec = spec.model_copy(update={"base_ref": self._changes.resolve_commit(draft.base)})
        content = render_spec_yaml(spec, self._max_lines)
        # Check the budget before writing so a bloated spec never lands on disk.
        self._check_budget(len(content.splitlines()), spec.id)
        path = self._repo.save_spec(spec.id, content)
        return self._activate_new(path, approve=approve)

    def activate(self, spec_path: str, *, approve: bool) -> LoadedSpec:
        """Make an existing spec file active after validating schema and budget.

        The pointer only moves once the spec is valid, so a rejected spec never
        replaces the active one. With approve, its exact text is approved too.

        Raises:
            SpecNotFoundError: The file does not exist.
            SpecValidationError: The spec is invalid or over budget.
        """
        loaded = self._repo.load_spec(spec_path)
        self._check_budget(loaded.line_count, loaded.path)
        self._store.set_active(loaded.path)
        if approve:
            self.approve(loaded)
        logger.info("Activated spec %s (%d lines)", loaded.spec.id, loaded.line_count)
        return loaded

    def _activate_new(self, path: str, *, approve: bool) -> LoadedSpec:
        """Activate the file init just wrote, removing it again if state cannot be saved."""
        try:
            # The file is new, so an approval stored for its path belongs to a file that is
            # gone. Kept, it would approve a proposal that repeats the old text.
            self._store.revoke(path)
            return self.activate(path, approve=approve)
        except StateError:
            # Left behind, the file would make the next init of this id fail as a duplicate.
            self._repo.discard_spec(path)
            raise

    def approve(self, loaded: LoadedSpec) -> None:
        """Approve exactly the spec version a human just reviewed.

        Taking the reviewed LoadedSpec (not re-reading the file) means an edit made
        between review and approval is never approved by accident. Approvals are kept
        per spec path, so approving one spec leaves every other approval in place.
        """
        self._store.approve(loaded.path, ApprovalRecord(fingerprint=loaded.fingerprint))

    def is_approved(self, loaded: LoadedSpec) -> bool:
        """Return True when a human approved exactly this spec text."""
        return is_approved(self._store, loaded)

    def active_spec(self) -> LoadedSpec:
        """Return the active spec.

        Raises:
            NoActiveSpecError: No spec has been activated.
        """
        return load_active_spec(self._repo, self._store)

    def _check_budget(self, line_count: int, label: str) -> None:
        """Raise if line_count exceeds the atomic line budget."""
        if line_count > self._max_lines:
            msg = f"Spec '{label}' is {line_count} lines; the limit is {self._max_lines}."
            raise SpecValidationError(msg)
