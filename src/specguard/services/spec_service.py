"""Spec lifecycle use cases: create, activate and inspect atomic contracts."""

import logging

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import MAX_SPEC_LINES, LoadedSpec
from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.system_ports import ChangeSetPort
from specguard.services.spec_draft import SpecDraft
from specguard.services.spec_template import render_spec_yaml

logger = logging.getLogger(__name__)


class SpecService:
    """Creates and activates specs. All I/O goes through the injected ports."""

    def __init__(
        self, repo: SpecRepositoryPort, changes: ChangeSetPort, max_lines: int = MAX_SPEC_LINES
    ) -> None:
        """Create the service.

        Args:
            repo: Spec persistence.
            changes: Resolves the starting commit recorded as base_ref.
            max_lines: Line budget enforced when a spec is created or activated.
        """
        self._repo = repo
        self._changes = changes
        self._max_lines = max_lines

    def init_spec(self, draft: SpecDraft) -> LoadedSpec:
        """Write a starter spec from draft, pinned to its base commit, and activate it.

        Raises:
            SpecValidationError: Invalid draft, over budget, or the spec already exists.
            CommandExecutionError: draft.base does not resolve to a commit.
        """
        spec = draft.to_spec()
        # Pin the sha now: if the agent later commits its work, HEAD moves but the
        # recorded base does not, so the gates still see every change.
        spec = spec.model_copy(update={"base_ref": self._changes.resolve_commit(draft.base)})
        content = render_spec_yaml(spec, self._max_lines)
        # Check the budget before writing so a bloated spec never lands on disk.
        self._check_budget(len(content.splitlines()), spec.id)
        path = self._repo.save_spec(spec.id, content)
        return self.activate(path)

    def activate(self, spec_path: str) -> LoadedSpec:
        """Make an existing spec file active after validating schema and budget.

        The pointer only moves once the spec is valid, so a rejected spec never
        replaces the active one.

        Raises:
            SpecNotFoundError: The file does not exist.
            SpecValidationError: The spec is invalid or over budget.
        """
        loaded = self._repo.load_spec(spec_path)
        self._check_budget(loaded.line_count, loaded.path)
        self._repo.set_active(loaded.path)
        logger.info("Activated spec %s (%d lines)", loaded.spec.id, loaded.line_count)
        return loaded

    def active_spec(self) -> LoadedSpec:
        """Return the active spec.

        Raises:
            NoActiveSpecError: No spec has been activated.
        """
        return self._repo.load_active()

    def _check_budget(self, line_count: int, label: str) -> None:
        """Raise if line_count exceeds the atomic line budget."""
        if line_count > self._max_lines:
            msg = f"Spec '{label}' is {line_count} lines; the limit is {self._max_lines}."
            raise SpecValidationError(msg)
