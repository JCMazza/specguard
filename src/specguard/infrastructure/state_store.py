"""specguard's own state files: the active-spec pointer and the human approval record."""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class StateStore:
    """Reads and atomically writes small single-value files under the state directory."""

    def __init__(self, state_dir: Path) -> None:
        """Create the store.

        Args:
            state_dir: Directory holding the state files (created on first write).
        """
        self._active = state_dir / "active"
        self._approved = state_dir / "approved"

    def read_active(self) -> str | None:
        """Return the active spec's root-relative path, or None if none is set."""
        return self._read(self._active)

    def write_active(self, rel_path: str) -> None:
        """Point at a new active spec."""
        self._write(self._active, rel_path)

    def read_approval(self) -> str | None:
        """Return the fingerprint a human last approved, or None."""
        return self._read(self._approved)

    def write_approval(self, fingerprint: str) -> None:
        """Record an approved spec fingerprint."""
        self._write(self._approved, fingerprint)

    def _read(self, path: Path) -> str | None:
        """Return a state file's stripped content, or None when absent or empty."""
        if not path.is_file():
            return None
        return path.read_text(encoding="utf-8").strip() or None

    def _write(self, path: Path, value: str) -> None:
        """Write then rename, so a crash never leaves a half-written state file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        pending = path.with_name(f"{path.name}.tmp")
        pending.write_text(value + "\n", encoding="utf-8")
        pending.replace(path)
        logger.debug("Wrote %s", path.name)
