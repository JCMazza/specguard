"""Confined, size-aware access to files inside the project root."""

import hashlib
import logging
from collections.abc import Iterable
from pathlib import Path, PurePath

from specguard.domain.exceptions import SpecGuardError, SpecValidationError
from specguard.infrastructure.stand_in_digest import UNREAD, stand_in_digest

logger = logging.getLogger(__name__)


def is_foreign(roots: Iterable[PurePath], rel_path: str) -> bool:
    """Return True when rel_path, by its text alone, is anchored outside every root.

    Joining a root with an absolute path, a path on another drive or a UNC path gives
    that path back, no longer under the root. Asking the filesystem about it would
    already be too much: on Windows, looking up a UNC path contacts the host it names.
    A relative path stays under the root it is joined to, wherever its '..' segments
    lead; only the filesystem can tell.

    Args:
        roots: Every spelling of the project root an absolute path may use.
        rel_path: The path as it was written.
    """
    return not any((root / rel_path).is_relative_to(root) for root in roots)


def _escape(rel_path: str) -> SpecValidationError:
    """Build the refusal for a path that leads out of the project."""
    return SpecValidationError(f"Path '{rel_path}' escapes the project root.")


class ProjectFiles:
    """Resolves and reads project files, never following a path outside the root."""

    def __init__(self, root: Path) -> None:
        """Create the accessor.

        Args:
            root: Project root; every path must resolve inside it.
        """
        self.root = root.resolve()
        # A person may spell the root as they gave it, through a link or a mapped drive.
        self._spellings = (self.root, root.absolute())
        # Many files share a directory, so each directory is resolved once (resolve()
        # costs one lstat per path component).
        self._dirs: dict[Path, Path] = {}

    def resolve(self, rel_path: str) -> Path:
        """Resolve rel_path, following symlinks.

        Raises:
            SpecValidationError: The path escapes the project root. A path anchored
                outside it is refused before the filesystem is asked anything.
        """
        if is_foreign(self._spellings, rel_path):
            raise _escape(rel_path)
        candidate = self.root / rel_path
        if candidate.name in {"", ".", ".."}:
            target = candidate.resolve()
        else:
            target = self._resolve_dir(candidate.parent) / candidate.name
            if target.is_symlink():
                target = target.resolve()
        if not target.is_relative_to(self.root):
            raise _escape(rel_path)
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

    def digest(self, rel_path: str) -> str | None:
        """Return the SHA-256 of the file's bytes, or a stand-in when they cannot be read.

        Nothing outside the root is read: a link leading out of it, like a directory or a
        link to nothing, is digested as what it is (see FileDigestPort). A path anchored
        outside the root is not looked up at all: it gets the stand-in whether or not
        anything is there, so a snapshot that lists it cannot lose it.
        """
        if is_foreign(self._spellings, rel_path):
            return UNREAD
        try:
            with self.resolve(rel_path).open("rb") as handle:
                return hashlib.file_digest(handle, "sha256").hexdigest()
        except (OSError, SpecGuardError):
            logger.debug("No readable bytes at %s", rel_path, exc_info=True)
            return stand_in_digest(self.root / rel_path)

    def _resolve_dir(self, directory: Path) -> Path:
        """Resolve a directory once per instance."""
        resolved = self._dirs.get(directory)
        if resolved is None:
            resolved = self._dirs[directory] = directory.resolve()
        return resolved
