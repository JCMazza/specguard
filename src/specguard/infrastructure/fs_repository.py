"""Filesystem implementation of SpecRepositoryPort."""

import hashlib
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
from specguard.infrastructure.state_store import StateStore

logger = logging.getLogger(__name__)


class FsSpecRepository:
    """Stores specs under specs/ and state (pointer, approval, assumptions) in .specguard/."""

    def __init__(self, root: Path) -> None:
        """Create a repository rooted at a project directory.

        Args:
            root: Project root; every path the repository touches must stay inside it.
        """
        self._root = root.resolve()
        self._state = StateStore(self._root / STATE_DIR)
        self._log = AssumptionLog(self._root / STATE_DIR / "assumptions.jsonl")

    def load_active(self) -> LoadedSpec:
        """Load the spec named by .specguard/active (see SpecRepositoryPort)."""
        active = self._state.read_active()
        if active is None:
            msg = "No active spec. Run `specguard init <id>` first."
            raise NoActiveSpecError(msg)
        return self.load_spec(active)

    def load_spec(self, spec_path: str) -> LoadedSpec:
        """Load and validate a spec by path without activating it (see SpecRepositoryPort)."""
        rel = self._relative(spec_path)
        text = self.read_file(rel)
        if text is None:
            msg = f"Spec '{spec_path}' does not exist."
            raise SpecNotFoundError(msg)
        spec = parse_spec(text, Path(rel).suffix, rel)
        logger.debug("Loaded spec %s from %s", spec.id, rel)
        fingerprint = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return LoadedSpec(
            spec=spec, path=rel, line_count=len(text.splitlines()), fingerprint=fingerprint
        )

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
        self._state.write_active(rel)
        logger.info("Active spec set to %s", rel)

    def approve(self, fingerprint: str) -> None:
        """Record the approved spec fingerprint in .specguard/approved."""
        self._state.write_approval(fingerprint)
        logger.info("Approved spec fingerprint %s", fingerprint[:12])

    def approved_fingerprint(self) -> str | None:
        """Return the fingerprint stored in .specguard/approved, if any."""
        return self._state.read_approval()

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
