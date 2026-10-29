"""Filesystem implementation of SpecRepositoryPort."""

import logging
from pathlib import Path

from specguard.domain.conventions import SPEC_DIR, STATE_DIR
from specguard.domain.exceptions import (
    NoActiveSpecError,
    SpecGuardError,
    SpecNotFoundError,
    SpecValidationError,
)
from specguard.domain.models import Assumption, LoadedSpec
from specguard.infrastructure.assumption_log import AssumptionLog
from specguard.infrastructure.spec_parser import parse_spec

logger = logging.getLogger(__name__)


class FsSpecRepository:
    """Stores specs under specs/ and state (active pointer, assumptions) under .specguard/."""

    def __init__(self, root: Path) -> None:
        """Create a repository rooted at a project directory.

        Args:
            root: Project root; every path the repository touches must stay inside it.
        """
        self._root = root.resolve()
        self._active = self._root / STATE_DIR / "active"
        self._log = AssumptionLog(self._root / STATE_DIR / "assumptions.jsonl")

    def load_active(self) -> LoadedSpec:
        """Load the spec named by .specguard/active (see SpecRepositoryPort)."""
        if not self._active.is_file():
            msg = "No active spec. Run `specguard init <id>` first."
            raise NoActiveSpecError(msg)
        return self.load_spec(self._active.read_text(encoding="utf-8").strip())

    def load_spec(self, spec_path: str) -> LoadedSpec:
        """Load and validate a spec by path without activating it (see SpecRepositoryPort)."""
        rel = self._relative(spec_path)
        text = self.read_file(rel)
        if text is None:
            msg = f"Spec '{spec_path}' does not exist."
            raise SpecNotFoundError(msg)
        spec = parse_spec(text, Path(rel).suffix, rel)
        logger.debug("Loaded spec %s from %s", spec.id, rel)
        return LoadedSpec(spec=spec, path=rel, line_count=len(text.splitlines()))

    def save_spec(self, spec_id: str, content: str) -> str:
        """Write specs/<spec_id>.spec.yaml, refusing to overwrite (see SpecRepositoryPort)."""
        rel = f"{SPEC_DIR}/{spec_id}.spec.yaml"
        target = self._resolve(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            # Mode "x" makes the existence check and the create a single atomic step.
            with target.open("x", encoding="utf-8") as handle:
                handle.write(content)
        except FileExistsError as exc:
            msg = f"Spec '{rel}' already exists."
            raise SpecValidationError(msg) from exc
        logger.info("Wrote spec %s", rel)
        return rel

    def set_active(self, spec_path: str) -> None:
        """Point .specguard/active at an existing spec file (see SpecRepositoryPort)."""
        rel = self._relative(spec_path)
        if not (self._root / rel).is_file():
            msg = f"Spec '{spec_path}' does not exist."
            raise SpecNotFoundError(msg)
        self._active.parent.mkdir(parents=True, exist_ok=True)
        # Write then rename: a crash can never leave a half-written pointer behind.
        pending = self._active.with_name("active.tmp")
        pending.write_text(rel + "\n", encoding="utf-8")
        pending.replace(self._active)
        logger.info("Active spec set to %s", rel)

    def read_file(self, rel_path: str) -> str | None:
        """Read a project file as UTF-8, or None if unavailable (see SpecRepositoryPort)."""
        try:
            # utf-8-sig drops a leading byte-order mark, which would otherwise break parsing.
            return self._resolve(rel_path).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError, SpecGuardError):
            logger.debug("Unreadable project file %s", rel_path, exc_info=True)
            return None

    def append_assumption(self, assumption: Assumption) -> None:
        """Append to .specguard/assumptions.jsonl."""
        self._log.append(assumption)

    def list_assumptions(self) -> tuple[Assumption, ...]:
        """Return all assumptions from .specguard/assumptions.jsonl."""
        return self._log.read_all()

    def _relative(self, rel_path: str) -> str:
        """Canonical root-relative posix form, so './x', 'a/../x' and absolute paths agree."""
        return self._resolve(rel_path).relative_to(self._root).as_posix()

    def _resolve(self, rel_path: str) -> Path:
        """Resolve a project-relative path, rejecting anything that escapes the root."""
        # resolve() collapses '..' and symlinks first, so the containment check is real.
        target = (self._root / rel_path).resolve()
        if not target.is_relative_to(self._root):
            msg = f"Path '{rel_path}' escapes the project root."
            raise SpecValidationError(msg)
        return target
