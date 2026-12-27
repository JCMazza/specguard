"""RepoScannerPort implementation: git's file list, or a safe walk outside git."""

import logging
import os
from pathlib import Path

from specguard.domain.system_ports import CommandRunnerPort
from specguard.infrastructure.git_cli import GIT_TIMEOUT_S, GitCli

logger = logging.getLogger(__name__)

MAX_FILES = 5000
# Directories that never hold the code a task is about (vendored, generated, caches).
SKIP_DIRS = frozenset({"node_modules", "__pycache__", "venv", "dist", "build", "target"})


class GitRepoScanner:
    """Lists project files via `git ls-files`, walking the directory when git is unavailable."""

    def __init__(
        self,
        runner: CommandRunnerPort,
        root: Path,
        timeout_s: float = GIT_TIMEOUT_S,
        max_files: int = MAX_FILES,
    ) -> None:
        """Create the scanner.

        Args:
            runner: Executes git in the project root and returns its output whole.
            root: Project root, used for the directory-walk fallback.
            timeout_s: Timeout for the git call.
            max_files: Cap on the directory walk outside git (git listings are complete;
                framing bounds its own reads).
        """
        self._git = GitCli(runner, timeout_s)
        self._root = root
        self._max_files = max_files

    def list_files(self) -> tuple[str, ...]:
        """Return tracked plus untracked, non-ignored files (see RepoScannerPort)."""
        result = self._git.run("ls-files", "-z", "--cached", "--others", "--exclude-standard")
        if result.ok:
            # A trailing slash marks an untracked directory with its own .git, not a file.
            paths = {p for p in result.stdout.split("\0") if p and not p.endswith("/")}
            return tuple(sorted(paths))
        logger.info("git ls-files failed (%s); walking %s", result.stderr.strip(), self._root)
        return tuple(self._walk()[: self._max_files])

    def _walk(self) -> list[str]:
        """Walk the root deterministically, skipping hidden and vendored paths, up to the cap."""
        found: list[str] = []
        # followlinks=False (the default) prevents symlink loops and escapes from the root.
        for current, dirnames, filenames in os.walk(self._root):
            # Sorting in place fixes the traversal order, so the cap cuts deterministically.
            dirnames[:] = sorted(
                d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS
            )
            relative = Path(current).relative_to(self._root)
            found += [(relative / f).as_posix() for f in sorted(filenames) if not f.startswith(".")]
            if len(found) >= self._max_files:
                break
        return sorted(found)
