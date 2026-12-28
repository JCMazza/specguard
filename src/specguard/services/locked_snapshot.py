"""The snapshot of a spec's locked files: which project files match, and what they contain."""

import posixpath
from collections.abc import Sequence
from fnmatch import fnmatchcase

from specguard.domain.models import LockedFile
from specguard.domain.system_ports import FileDigestPort, RepoScannerPort


def _matches(path: str, patterns: Sequence[str]) -> bool:
    """Return True if a project-relative posix path matches any locked pattern.

    A pattern containing '/' is matched against the whole path, where '*' also crosses
    '/', so 'tests/acceptance/*' locks a directory; any other pattern is matched against
    the file name. fnmatchcase keeps letter case significant on every OS (fnmatch folds
    it on Windows only), so one tree gets one verdict everywhere.
    """
    name = posixpath.basename(path)
    return any(fnmatchcase(path if "/" in pattern else name, pattern) for pattern in patterns)


class LockedSnapshotService:
    """LockedFilesPort over the project's file list and file contents.

    `approve` records what this returns, and the locked-tests gate compares the record
    with what it returns later. All I/O goes through the injected ports.
    """

    def __init__(self, scanner: RepoScannerPort, files: FileDigestPort) -> None:
        """Create the service.

        Args:
            scanner: Lists the project's files: tracked and untracked, never ignored ones.
            files: Digests what a listed path holds.
        """
        self._scanner = scanner
        self._files = files

    def snapshot(self, patterns: Sequence[str]) -> tuple[LockedFile, ...]:
        """Return each file matching patterns with the SHA-256 of its bytes, sorted by path.

        Every listed path that exists is included, whatever it holds: one left out could
        be added or edited unseen. Only an absent path is skipped. Git lists a file
        deleted from the working tree for as long as its index holds it, and skipping it
        is what lets the gate report it as deleted.
        """
        matching = sorted(path for path in self._scanner.list_files() if _matches(path, patterns))
        digests = ((path, self._files.digest(path)) for path in matching)
        return tuple(
            LockedFile(path=path, sha256=digest, stamp=self._files.stamp(path))
            for path, digest in digests
            if digest is not None
        )
