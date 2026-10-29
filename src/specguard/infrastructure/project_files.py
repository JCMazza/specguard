"""Confined, size-aware access to files inside the project root."""

import logging
from pathlib import Path

from specguard.domain.exceptions import SpecGuardError, SpecValidationError

logger = logging.getLogger(__name__)


class ProjectFiles:
    """Resolves and reads project files, never following a path outside the root."""

    def __init__(self, root: Path) -> None:
        """Create the accessor.

        Args:
            root: Project root; every path must resolve inside it.
        """
        self.root = root.resolve()
        # Many files share a directory, so each directory is resolved once (resolve()
        # costs one lstat per path component).
        self._dirs: dict[Path, Path] = {}

    def resolve(self, rel_path: str) -> Path:
        """Resolve rel_path, following symlinks.

        Raises:
            SpecValidationError: The path escapes the project root.
        """
        candidate = self.root / rel_path
        if candidate.name in {"", ".", ".."}:
            target = candidate.resolve()
        else:
            target = self._resolve_dir(candidate.parent) / candidate.name
            if target.is_symlink():
                target = target.resolve()
        if not target.is_relative_to(self.root):
            msg = f"Path '{rel_path}' escapes the project root."
            raise SpecValidationError(msg)
        return target

    def relative(self, rel_path: str) -> str:
        """Canonical root-relative posix form, so './x', 'a/../x' and absolute paths agree."""
        return self.resolve(rel_path).relative_to(self.root).as_posix()

    def read(self, rel_path: str, max_bytes: int | None = None) -> str | None:
        """Read UTF-8 text, or None if missing, unreadable, outside the root or too large.

        The size is checked with stat() before reading, so huge files cost no memory.
        """
        try:
            target = self.resolve(rel_path)
            if max_bytes is not None and target.stat().st_size > max_bytes:
                return None
            # utf-8-sig drops a leading byte-order mark, which would otherwise break parsing.
            return target.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError, SpecGuardError):
            logger.debug("Unreadable project file %s", rel_path, exc_info=True)
            return None

    def _resolve_dir(self, directory: Path) -> Path:
        """Resolve a directory once per instance."""
        resolved = self._dirs.get(directory)
        if resolved is None:
            resolved = self._dirs[directory] = directory.resolve()
        return resolved
