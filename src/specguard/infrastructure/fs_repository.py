"""Filesystem implementation of SpecRepositoryPort."""

import hashlib
import logging
from pathlib import Path

from specguard.domain.conventions import SPEC_DIR
from specguard.domain.exceptions import SpecGuardError, SpecNotFoundError, SpecValidationError
from specguard.domain.models import Assumption, LoadedSpec
from specguard.infrastructure.assumption_log import AssumptionLog
from specguard.infrastructure.project_files import ProjectFiles
from specguard.infrastructure.spec_parser import parse_spec
from specguard.infrastructure.state_location import display_path
from specguard.infrastructure.work_tree import enclosing_work_tree
from specguard.infrastructure.write_stamp import write_stamp

logger = logging.getLogger(__name__)


class FsSpecRepository:
    """Stores specs under specs/ and the assumption log in .specguard/."""

    def __init__(self, root: Path) -> None:
        """Create a repository rooted at a project directory.

        Args:
            root: Project root; every path the repository touches must stay inside it.
        """
        self._files = ProjectFiles(root)
        self._log = AssumptionLog(self._files)

    @property
    def root(self) -> str:
        """Return the resolved project root (see SpecRepositoryPort)."""
        return display_path(self._files.root)

    @property
    def enclosing_repository(self) -> str | None:
        """Return the top of the work tree around the root (see SpecRepositoryPort)."""
        top = enclosing_work_tree(self._files.root)
        return None if top is None else display_path(top)

    def load_spec(self, spec_path: str) -> LoadedSpec:
        """Load and validate a spec by path (see SpecRepositoryPort)."""
        rel = self._files.relative(spec_path)
        text = self.read_file(rel)
        if text is None:
            raise self._unloadable(spec_path, rel)
        spec = parse_spec(text, Path(rel).suffix, rel)
        logger.debug("Loaded spec %s from %s", spec.id, rel)
        fingerprint = hashlib.sha256(text.encode("utf-8")).hexdigest()
        lines, chars = len(text.splitlines()), len(text)
        return LoadedSpec(
            spec=spec, path=rel, line_count=lines, char_count=chars, fingerprint=fingerprint
        )

    def _unloadable(self, spec_path: str, rel: str) -> SpecGuardError:
        """Say whether a spec that could not be read is missing, a directory or not text."""
        target = self._files.resolve(rel)
        if target.is_dir():
            named = "is a directory. Name a spec file, such as specs/<id>.spec.yaml."
            return SpecValidationError(f"Spec '{spec_path}' {named}")
        if target.exists():
            readable = "is not a readable UTF-8 text file. Save it as UTF-8 text."
            return SpecValidationError(f"Spec '{spec_path}' {readable}")
        return SpecNotFoundError(f"Spec '{spec_path}' does not exist.")

    def save_spec(self, spec_id: str, content: str) -> str:
        """Write specs/<spec_id>.spec.yaml, refusing to overwrite (see SpecRepositoryPort)."""
        rel = f"{SPEC_DIR}/{spec_id}.spec.yaml"
        target = self._files.resolve(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            # Mode "x" makes the existence check and the create a single atomic step;
            # LF on every OS keeps committed specs free of CRLF.
            with target.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
        except FileExistsError as exc:
            msg = (
                f"Spec '{rel}' already exists. Edit that file and ask the user to run "
                "`specguard approve`, or choose a new id."
            )
            raise SpecValidationError(msg) from exc
        logger.info("Wrote spec %s", rel)
        return rel

    def discard_spec(self, spec_path: str) -> None:
        """Delete a spec file that save_spec wrote (see SpecRepositoryPort)."""
        self._files.resolve(spec_path).unlink(missing_ok=True)
        logger.info("Removed spec %s", spec_path)

    def read_file(self, rel_path: str) -> str | None:
        """Read a project file as UTF-8, or None if unavailable (see SourceReaderPort)."""
        return self._files.read(rel_path)

    def read_source(self, rel_path: str, max_bytes: int) -> str | None:
        """Read a file of at most max_bytes, or None (see SourceReaderPort)."""
        return self._files.read(rel_path, max_bytes)

    def digest(self, rel_path: str) -> str | None:
        """Digest what is at rel_path; None only when nothing is there (see FileDigestPort)."""
        return self._files.digest(rel_path)

    def stamp(self, rel_path: str) -> str:
        """Return what changes when rel_path is written (see FileDigestPort)."""
        return write_stamp(self._files.root / rel_path)

    def is_file(self, rel_path: str) -> bool:
        """Return True when rel_path names a file in the project (see SourceReaderPort)."""
        return self._files.is_file(rel_path)

    def append_assumption(self, assumption: Assumption) -> None:
        """Append to .specguard/assumptions.jsonl."""
        self._log.append(assumption)

    def list_assumptions(self) -> tuple[Assumption, ...]:
        """Return all assumptions from .specguard/assumptions.jsonl."""
        return self._log.read_all()
