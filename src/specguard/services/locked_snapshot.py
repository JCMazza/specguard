"""The snapshot of a spec's locked files: which project files match, and what they contain."""

import hashlib
import posixpath
from collections.abc import Sequence
from fnmatch import fnmatchcase

from specguard.domain.models import LockedFile
from specguard.domain.ports import SourceReaderPort
from specguard.domain.system_ports import RepoScannerPort


def _matches(path: str, patterns: Sequence[str]) -> bool:
    """Return True if a project-relative posix path matches any locked pattern.

    A pattern containing '/' is matched against the whole path, where '*' also crosses
    '/', so 'tests/acceptance/*' locks a directory; any other pattern is matched against
    the file name. fnmatchcase keeps letter case significant on every OS (fnmatch folds
    it on Windows only), so one tree gets one verdict everywhere.
    """
    name = posixpath.basename(path)
    return any(fnmatchcase(path if "/" in pattern else name, pattern) for pattern in patterns)


def _digest(text: str) -> str:
    """Return the SHA-256 of text, the way a spec's fingerprint is taken."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class LockedSnapshotService:
    """LockedFilesPort over the project's file list and file contents.

    `approve` records what this returns, and the locked-tests gate compares the record
    with what it returns later. All I/O goes through the injected ports.
    """

    def __init__(self, scanner: RepoScannerPort, files: SourceReaderPort) -> None:
        """Create the service.

        Args:
            scanner: Lists the project's files: tracked and untracked, never ignored ones.
            files: Reads the content of a listed file.
        """
        self._scanner = scanner
        self._files = files

    def snapshot(self, patterns: Sequence[str]) -> tuple[LockedFile, ...]:
        """Return each file matching patterns with the SHA-256 of its text, sorted by path.

        A listed file that cannot be read as UTF-8 text is left out. Git lists a file
        deleted from the working tree for as long as its index holds it, and leaving it
        out is what lets the gate report it as deleted.
        """
        matching = sorted(path for path in self._scanner.list_files() if _matches(path, patterns))
        contents = ((path, self._files.read_file(path)) for path in matching)
        return tuple(
            LockedFile(path=path, sha256=_digest(text))
            for path, text in contents
            if text is not None
        )
