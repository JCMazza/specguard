"""Spec lifecycle use cases: create, activate and inspect atomic contracts."""

import logging
from collections.abc import Sequence

from pydantic import ValidationError

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import MAX_SPEC_LINES, AtomicSpec, Invariant, LoadedSpec
from specguard.domain.ports import SpecRepositoryPort
from specguard.services.spec_template import render_spec_yaml

logger = logging.getLogger(__name__)

DEFAULT_INTENT = "Describe the single observable behaviour this change delivers."


class SpecService:
    """Creates and activates specs. All I/O goes through the injected repository."""

    def __init__(self, repo: SpecRepositoryPort, max_lines: int = MAX_SPEC_LINES) -> None:
        """Create the service.

        Args:
            repo: Spec persistence.
            max_lines: Line budget enforced when a spec is created or activated.
        """
        self._repo = repo
        self._max_lines = max_lines

    def init_spec(
        self, spec_id: str, title: str, touches: Sequence[str], check_cmd: str
    ) -> LoadedSpec:
        """Write a starter spec for spec_id and make it the active contract.

        Args:
            spec_id: Slug id; also names the file.
            title: Human title.
            touches: Files the implementation must modify.
            check_cmd: Command for the starter invariant.

        Returns:
            The newly active spec.

        Raises:
            SpecValidationError: Invalid input, over budget, or the spec already exists.
        """
        spec = self._build(spec_id, title, touches, check_cmd)
        content = render_spec_yaml(spec, self._max_lines)
        # Check the budget before writing so a bloated spec never lands on disk.
        self._check_budget(len(content.splitlines()), spec_id)
        path = self._repo.save_spec(spec.id, content)
        return self.activate(path)

    def activate(self, spec_path: str) -> LoadedSpec:
        """Make an existing spec file active after validating schema and budget.

        Raises:
            SpecNotFoundError: The file does not exist.
            SpecValidationError: The spec is invalid or over budget.
        """
        self._repo.set_active(spec_path)
        loaded = self._repo.load_active()
        self._check_budget(loaded.line_count, loaded.path)
        logger.info("Activated spec %s (%d lines)", loaded.spec.id, loaded.line_count)
        return loaded

    def active_spec(self) -> LoadedSpec:
        """Return the active spec.

        Raises:
            NoActiveSpecError: No spec has been activated.
        """
        return self._repo.load_active()

    def _build(
        self, spec_id: str, title: str, touches: Sequence[str], check_cmd: str
    ) -> AtomicSpec:
        """Validate CLI-style inputs into an AtomicSpec with one starter invariant."""
        try:
            invariant = Invariant(id="checks-pass", description="Checks pass.", command=check_cmd)
            return AtomicSpec(
                id=spec_id,
                title=title,
                intent=DEFAULT_INTENT,
                touches=tuple(touches),
                invariants=(invariant,),
            )
        except ValidationError as exc:
            first = exc.errors()[0]
            field = ".".join(map(str, first["loc"]))
            msg = f"Invalid spec '{spec_id}': {field}: {first['msg']}"
            raise SpecValidationError(msg) from exc

    def _check_budget(self, line_count: int, label: str) -> None:
        """Raise if line_count exceeds the atomic line budget."""
        if line_count > self._max_lines:
            msg = f"Spec '{label}' is {line_count} lines; the limit is {self._max_lines}."
            raise SpecValidationError(msg)
