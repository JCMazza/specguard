"""ChangeSetPort implementation backed by git (numstat vs base ref + untracked files)."""

import logging
import stat
from pathlib import Path

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import FileChange
from specguard.domain.system_ports import CommandRunnerPort
from specguard.infrastructure.dropped_files import possibly_changed
from specguard.infrastructure.excluded_files import excluded_files
from specguard.infrastructure.git_cli import BUILT_IN_DIFF, GIT_TIMEOUT_S, GitCli
from specguard.infrastructure.git_filters import naming_unrun_filters, repository_filters
from specguard.infrastructure.git_objects import lstat_mode
from specguard.infrastructure.git_refs import commit_query, why_unresolved
from specguard.infrastructure.hidden_changes import HiddenChanges
from specguard.infrastructure.hidden_pins import pinning_hidden_files
from specguard.infrastructure.planted_ignores import planted_ignores
from specguard.infrastructure.work_tree import require_project_work_tree

logger = logging.getLogger(__name__)

# Followed by the base commit, this compares it with the working tree, so committed,
# staged and unstaged edits all count. --no-renames turns a rename into delete + add.
# --relative keeps paths relative to the project root even when it is a subdirectory of
# the repository, matching `ls-files` and the spec's touches. --ignore-submodules=none
# overrides diff.ignoreSubmodules, so configuration cannot hide a submodule change.
_COUNTS = ("diff", *BUILT_IN_DIFF, "--numstat", "-z", "--no-renames")
NUMSTAT = (*_COUNTS, "--relative", "--ignore-submodules=none")


def _change(record: str) -> FileChange:
    """Build a FileChange from one "added<TAB>deleted<TAB>path" numstat record."""
    added, deleted, path = record.split("\t", 2)
    if added == "-":
        # Git counts no lines for binary content, nor for text under a `-diff` or
        # `binary` attribute, so the record says only that the file changed.
        return FileChange(path=path, binary=True)
    return FileChange(path=path, added=int(added), deleted=int(deleted))


def parse_numstat(output: str) -> list[FileChange]:
    """Parse `git diff --numstat -z --no-renames` output into FileChanges.

    Records are terminated by NUL, which keeps paths containing tabs, newlines or
    quotes intact.
    """
    return [_change(record) for record in output.split("\0") if record]


def _unindexed(git: GitCli, base_ref: str, path: str) -> list[FileChange]:
    """Measure a file the index dropped against base_ref's copy; nothing if identical."""
    blob = f"{base_ref}:./{path}"
    numstat = git.output(*_COUNTS, blob, "--", path)
    # Git names this record relative to the repository, not to the project root.
    return [change.model_copy(update={"path": path}) for change in parse_numstat(numstat)]


class GitChangeSet:
    """Reports files changed since base_ref. Requires base_ref to resolve to a commit."""

    def __init__(
        self, runner: CommandRunnerPort, root: Path, timeout_s: float = GIT_TIMEOUT_S
    ) -> None:
        """Create the change set.

        Args:
            runner: Executes git in the project root and returns its output whole.
            root: Absolute project root: where the repository is looked for, and where
                flagged files are checked on disk.
            timeout_s: Timeout for each git call.
        """
        self._git = GitCli(runner, timeout_s)
        self._root = root

    def changes_since(self, base_ref: str) -> tuple[FileChange, ...]:
        """Tracked changes since base_ref plus untracked, non-ignored files (see port)."""
        self.resolve_commit(base_ref)
        require_project_work_tree(self._git, self._root)
        # Read for every query: the check command may have edited .git/config since the last.
        filters = repository_filters(self._git, self._root)
        git = self._git.overriding(filters.overrides)
        changes = self._listed_changes(git, base_ref)
        changes += HiddenChanges(git, self._root).find({change.path for change in changes})
        changes = naming_unrun_filters(git, self._root, filters.unrun, changes)
        changes = pinning_hidden_files(git, self._root, changes)
        logger.debug("%d changed file(s) since %s", len(changes), base_ref)
        return tuple(sorted(changes, key=lambda change: change.path))

    def _listed_changes(self, git: GitCli, base_ref: str) -> list[FileChange]:
        """Return git's diff against base_ref and the untracked files, however they are hidden."""
        tracked = parse_numstat(git.output(*NUMSTAT, base_ref, "--"))
        listing = git.output("ls-files", "-z", "--others", "--exclude-standard")
        visible = [FileChange(path=path, untracked=True) for path in listing.split("\0") if path]
        untracked = visible + excluded_files(git, self._root, {c.path for c in visible})
        untracked += planted_ignores(git, tracked + untracked)
        # A path in both lists left the index (`git rm --cached`) while its file stayed
        # on disk: git calls it deleted and brand new at once, whatever its content.
        dropped = {change.path for change in tracked} & {change.path for change in untracked}
        changes = [change for change in tracked + untracked if change.path not in dropped]
        suspects = possibly_changed(git, self._root, base_ref, dropped)
        return changes + [c for path in suspects for c in _unindexed(git, base_ref, path)]

    def is_directory(self, rel_path: str) -> bool:
        """Return True for a directory that git does not list as one path (see port)."""
        mode = lstat_mode(self._root / rel_path)
        if mode is None or not stat.S_ISDIR(mode):
            return False
        return rel_path not in self._git.output("ls-files", "-z", "--", rel_path).split("\0")

    def resolve_commit(self, ref: str) -> str:
        """Return the full sha of ref, or explain why git cannot name that commit."""
        result = self._git.run(*commit_query(ref))
        if not result.ok:
            raise CommandExecutionError(why_unresolved(self._git, self._root, ref, result))
        return result.stdout.strip()
