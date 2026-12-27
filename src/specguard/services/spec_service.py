"""Spec lifecycle use cases: create, activate and inspect atomic contracts."""

import logging

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import MAX_SPEC_CHARS, MAX_SPEC_LINES, LoadedSpec
from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.system_ports import ChangeSetPort
from specguard.services.spec_draft import SpecDraft
from specguard.services.spec_template import render_spec_yaml

logger = logging.getLogger(__name__)


class SpecService:
    """Creates and activates specs. All I/O goes through the injected ports."""

    def __init__(
        self,
        repo: SpecRepositoryPort,
        changes: ChangeSetPort,
        max_lines: int = MAX_SPEC_LINES,
        max_chars: int = MAX_SPEC_CHARS,
    ) -> None:
        """Create the service.

        Args:
            repo: Spec persistence.
            changes: Resolves the starting commit recorded as base_ref.
            max_lines: Line budget enforced when a spec is created or activated.
            max_chars: Character budget enforced at the same two moments.
        """
        self._repo = repo
        self._changes = changes
        self._max_lines = max_lines
        self._max_chars = max_chars

    def init_spec(self, draft: SpecDraft, *, approve: bool) -> LoadedSpec:
        """Write a starter spec from draft, pinned to its base commit, and activate it.

        Args:
            draft: What to create.
            approve: True only when a human asked for it (CLI). Specs proposed by an
                agent stay unapproved until a human runs `specguard approve`.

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
        self._check_budget(len(content.splitlines()), len(content), spec.id)
        path = self._repo.save_spec(spec.id, content)
        return self.activate(path, approve=approve)

    def activate(self, spec_path: str, *, approve: bool) -> LoadedSpec:
        """Make an existing spec file active after validating schema and budget.

        The pointer only moves once the spec is valid, so a rejected spec never
        replaces the active one. With approve, its exact text is approved too.

        Raises:
            SpecNotFoundError: The file does not exist.
            SpecValidationError: The spec is invalid or over budget.
        """
        loaded = self._repo.load_spec(spec_path)
        self._check_budget(loaded.line_count, loaded.char_count, loaded.path)
        self._repo.set_active(loaded.path)
        if approve:
            self._repo.approve(loaded.fingerprint)
        logger.info("Activated spec %s (%d lines)", loaded.spec.id, loaded.line_count)
        return loaded

    def approve(self, loaded: LoadedSpec) -> None:
        """Approve exactly the spec version a human just reviewed.

        Taking the reviewed LoadedSpec (not re-reading the file) means an edit made
        between review and approval is never approved by accident.
        """
        self._repo.approve(loaded.fingerprint)

    def is_approved(self, loaded: LoadedSpec) -> bool:
        """Return True when a human approved exactly this spec text."""
        return self._repo.approved_fingerprint() == loaded.fingerprint

    def active_spec(self) -> LoadedSpec:
        """Return the active spec.

        Raises:
            NoActiveSpecError: No spec has been activated.
        """
        return self._repo.load_active()

    def _check_budget(self, lines: int, chars: int, label: str) -> None:
        """Raise if the spec text is over the atomic budget in lines or in characters."""
        if lines > self._max_lines or chars > self._max_chars:
            msg = (
                f"Spec '{label}' is {lines} lines and {chars} characters; the limit is "
                f"{self._max_lines} lines and {self._max_chars} characters. Split it."
            )
            raise SpecValidationError(msg)
