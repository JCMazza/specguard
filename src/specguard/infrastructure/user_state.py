"""Per-user state on disk: one JSON record per project, kept outside every repository."""

import logging
import os
import tempfile
from pathlib import Path

from pydantic import ValidationError

from specguard.domain.exceptions import StateError
from specguard.domain.models import ApprovalRecord
from specguard.infrastructure.state_location import STATE_DIR_ENV, display_path, project_key
from specguard.infrastructure.state_record import ProjectState

logger = logging.getLogger(__name__)

PROJECTS_DIR = "projects"
# Owner-only: the record lists which contracts, and so which commands, this user approved.
PRIVATE_DIR_MODE = 0o700


class UserStateStore:
    """ApprovalStorePort over <state dir>/projects/<key>.json, replaced whole on each write."""

    def __init__(self, state_dir: Path, root: Path) -> None:
        """Open the record of one project.

        Args:
            state_dir: The per-user state directory (see state_location.state_home).
            root: Project root; the record is named after its resolved path.
        """
        resolved = root.resolve()
        self._state_dir = state_dir
        self._root = display_path(resolved)
        self._file = state_dir / PROJECTS_DIR / f"{project_key(resolved)}.json"

    def active_path(self) -> str | None:
        """Return the active spec's path, or None (see ApprovalStorePort)."""
        return self._load().active

    def set_active(self, spec_path: str) -> None:
        """Make spec_path the active spec (see ApprovalStorePort)."""
        self._save(self._load().model_copy(update={"active": spec_path}))
        logger.info("Active spec set to %s", spec_path)

    def clear_active(self) -> None:
        """Forget the active spec, keeping approvals (see ApprovalStorePort)."""
        self._save(self._load().model_copy(update={"active": None}))

    def approval(self, spec_path: str) -> ApprovalRecord | None:
        """Return what was approved for spec_path, or None (see ApprovalStorePort)."""
        return self._load().approvals.get(spec_path)

    def approve(self, spec_path: str, record: ApprovalRecord) -> None:
        """Record an approval for spec_path (see ApprovalStorePort)."""
        state = self._load()
        approvals = {**state.approvals, spec_path: record}
        self._save(state.model_copy(update={"approvals": approvals}))
        logger.info("Approved %s at fingerprint %s", spec_path, record.fingerprint[:12])

    def revoke(self, spec_path: str) -> None:
        """Mark the approval for spec_path as revoked, if it counts (see ApprovalStorePort)."""
        state = self._load()
        record = state.approvals.get(spec_path)
        if record is not None and not record.revoked:
            revoked = record.model_copy(update={"revoked": True})
            approvals = {**state.approvals, spec_path: revoked}
            self._save(state.model_copy(update={"approvals": approvals}))
            logger.info("Revoked the approval of %s", spec_path)

    def _load(self) -> ProjectState:
        """Read the record; a missing file is a project without state, not an error."""
        try:
            return ProjectState.model_validate_json(self._file.read_bytes())
        except (FileNotFoundError, NotADirectoryError):
            return ProjectState(root=self._root)
        except (OSError, ValidationError) as exc:
            msg = (
                f"State file '{self._file}' is unreadable or was written by another specguard "
                "version. Delete it, then run `specguard use <spec file>`; "
                "the user approves again with `specguard approve`."
            )
            raise StateError(msg) from exc

    def _save(self, state: ProjectState) -> None:
        """Persist state, turning a filesystem refusal into a one-line error."""
        try:
            self._replace(state.model_dump_json(indent=2) + "\n")
        except OSError as exc:
            msg = (
                f"Cannot write specguard state under '{self._state_dir}' ({exc.strerror}). "
                f"Set {STATE_DIR_ENV} to a directory you can write to."
            )
            raise StateError(msg) from exc

    def _replace(self, text: str) -> None:
        """Write a temp file beside the record and rename it over the record.

        The rename is atomic, so a crash leaves either the old record or the new one.
        """
        directory = self._file.parent
        for private in (self._state_dir, directory):
            private.mkdir(mode=PRIVATE_DIR_MODE, parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(dir=directory, suffix=".tmp")
        pending = Path(name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            pending.replace(self._file)
        finally:
            # After a successful rename the name is gone; this only clears a failed attempt.
            pending.unlink(missing_ok=True)
