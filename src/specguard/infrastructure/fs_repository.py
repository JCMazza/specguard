"""Filesystem implementation of SpecRepositoryPort."""

import hashlib
import logging
from pathlib import Path

from specguard.domain.conventions import SPEC_DIR, STATE_DIR
from specguard.domain.exceptions import (
    NoActiveSpecError,
    SpecNotFoundError,
    SpecValidationError,
)
from specguard.domain.models import Assumption, LoadedSpec
from specguard.infrastructure.assumption_log import AssumptionLog
from specguard.infrastructure.project_files import ProjectFiles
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
        self._files = ProjectFiles(root)
        self._root = self._files.root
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
        rel = self._files.relative(spec_path)
        text = self.read_file(rel)
        if text is None:
            msg = f"Spec '{spec_path}' does not exist."
            raise SpecNotFoundError(msg)
        spec = parse_spec(text, Path(rel).suffix, rel)
        logger.debug("Loaded spec %s from %s", spec.id, rel)
        fingerprint = hashlib.sha256(text.encode("utf-8")).hexdigest()
        lines, chars = len(text.splitlines()), len(text)
        return LoadedSpec(
            spec=spec, path=rel, line_count=lines, char_count=chars, fingerprint=fingerprint
        )

    def save_spec(self, spec_id: str, content: str) -> str:
        """Write specs/<spec_id>.spec.yaml, refusing to overwrite (see SpecRepositoryPort)."""
        rel = f"{SPEC_DIR}/{spec_id}.spec.yaml"
        target = self._files.resolve(rel)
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
        rel = self._files.relative(spec_path)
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
        """Read a project file as UTF-8, or None if unavailable (see SourceReaderPort)."""
        return self._files.read(rel_path)

    def read_source(self, rel_path: str, max_bytes: int) -> str | None:
        """Read a file of at most max_bytes, or None (see SourceReaderPort)."""
        return self._files.read(rel_path, max_bytes)

    def is_file(self, rel_path: str) -> bool:
        """Return True when rel_path names a file in the project (see SourceReaderPort)."""
        return self._files.is_file(rel_path)

    def append_assumption(self, assumption: Assumption) -> None:
        """Append to .specguard/assumptions.jsonl."""
        self._log.append(assumption)

    def list_assumptions(self) -> tuple[Assumption, ...]:
        """Return all assumptions from .specguard/assumptions.jsonl."""
        return self._log.read_all()
