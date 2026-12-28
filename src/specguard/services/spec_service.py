"""Spec lifecycle use cases: propose, activate and close atomic contracts."""

import logging

from specguard.domain.exceptions import SpecGuardError
from specguard.domain.models import LoadedSpec
from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.state_ports import ApprovalStorePort
from specguard.domain.system_ports import ChangeSetPort
from specguard.services.active_spec import load_active_spec, no_active_spec
from specguard.services.declared_files import refuse_directories
from specguard.services.spec_draft import SpecDraft
from specguard.services.spec_writer import SizeBudget, pin_draft, write_spec

logger = logging.getLogger(__name__)


class SpecService:
    """Creates, activates and closes specs; it never approves one (see ApprovalService).

    All I/O goes through the injected ports.
    """

    def __init__(
        self,
        repo: SpecRepositoryPort,
        store: ApprovalStorePort,
        changes: ChangeSetPort,
        budget: SizeBudget | None = None,
    ) -> None:
        """Create the service.

        Args:
            repo: Spec files in the project.
            store: The user's active-spec pointer, and approvals to revoke.
            changes: Resolves the commit recorded as base_ref; lists uncommitted changes.
            budget: Lines and characters a spec may have when it is created or activated.
        """
        self._repo = repo
        self._store = store
        self._changes = changes
        self._budget = budget or SizeBudget()

    def init_spec(self, draft: SpecDraft, *, allow_dirty: bool = False) -> LoadedSpec:
        """Write a starter spec from draft, pinned to its base commit, and activate it.

        The spec is a proposal: nothing here approves it. The file is written only once
        the draft is known to be valid (see spec_writer), and is removed again if it
        cannot be activated, so a failed init can be repeated as it is. Pass allow_dirty
        only when a person chose to let uncommitted changes count as this spec's work.

        Raises:
            SpecValidationError: Invalid draft, over budget, a dirty tree or an existing spec.
            CommandExecutionError: draft.base does not resolve to a commit.
            StateError: The user's state cannot be read or written.
        """
        spec = pin_draft(self._changes, draft, allow_dirty=allow_dirty)
        path = write_spec(self._repo, spec, self._budget)
        try:
            # The file is new, so an approval stored for its path belongs to a file that
            # is gone. Kept, it would approve a proposal that repeats the old text.
            return self.activate(path, keep_approval=False)
        except SpecGuardError:
            # Left behind, the file would make the next init of this id fail as a duplicate.
            self._repo.discard_spec(path)
            raise

    def activate(self, spec_path: str, *, keep_approval: bool) -> LoadedSpec:
        """Make an existing spec file active after validating schema and budget.

        The pointer only moves once the spec is valid, so a rejected spec never
        replaces the active one.

        Args:
            spec_path: Project-relative or absolute path of the spec file.
            keep_approval: Pass True only when a person asked for the switch. Otherwise
                the approval stored for this path is revoked, so that activating a
                spec can never bring an approval back without the user.

        Raises:
            SpecNotFoundError: The file does not exist.
            SpecValidationError: The spec is invalid, over budget or declares a directory.
        """
        loaded = self._repo.load_spec(spec_path)
        self._budget.check(loaded.line_count, loaded.char_count, loaded.path)
        refuse_directories(self._changes, loaded)
        if not keep_approval:
            self._store.revoke(loaded.path)
        self._store.set_active(loaded.path)
        logger.info("Activated spec %s (%d lines)", loaded.spec.id, loaded.line_count)
        return loaded

    def close(self) -> str:
        """Clear the active pointer, so later work is not checked against this spec.

        Approvals are kept: the user can reopen the spec with `specguard use`.

        Returns:
            The id of the spec that was active, or its path if the file no longer loads.

        Raises:
            NoActiveSpecError: No spec is active.
        """
        path = self._store.active_path()
        if path is None:
            raise no_active_spec(self._repo)
        self._store.clear_active()
        try:
            return self._repo.load_spec(path).spec.id
        except SpecGuardError:
            # A deleted or broken spec file must not keep its pointer alive.
            return path

    def active_spec(self) -> LoadedSpec:
        """Return the active spec.

        Raises:
            NoActiveSpecError: No spec has been activated.
        """
        return load_active_spec(self._repo, self._store)
