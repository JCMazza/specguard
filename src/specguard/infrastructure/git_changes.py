"""ChangeSetPort implementation backed by git (numstat vs base ref + untracked files)."""

import logging
from pathlib import Path

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import FileChange
from specguard.domain.system_ports import CommandRunnerPort
from specguard.infrastructure.dropped_files import possibly_changed
from specguard.infrastructure.git_cli import GIT_TIMEOUT_S, GitCli
from specguard.infrastructure.git_repository import explain_unresolved, require_project_work_tree
from specguard.infrastructure.hidden_changes import HiddenChanges

logger = logging.getLogger(__name__)

# Followed by the base commit, this compares it with the working tree, so committed,
# staged and unstaged edits all count. --no-renames turns a rename into delete + add.
# --relative keeps paths relative to the project root even when it is a subdirectory of
# the repository, matching `ls-files` and the spec's touches. --ignore-submodules=none
# overrides diff.ignoreSubmodules, so configuration cannot hide a submodule change.
NUMSTAT = ("diff", "--numstat", "-z", "--no-renames", "--relative", "--ignore-submodules=none")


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
        self._hidden = HiddenChanges(self._git, root)

    def changes_since(self, base_ref: str) -> tuple[FileChange, ...]:
        """Tracked changes since base_ref plus untracked, non-ignored files (see port)."""
        self.resolve_commit(base_ref)
        require_project_work_tree(self._git, self._root)
        changes = self._visible_changes(base_ref)
        changes += self._hidden.find({change.path for change in changes})
        logger.debug("%d changed file(s) since %s", len(changes), base_ref)
        return tuple(sorted(changes, key=lambda change: change.path))

    def _visible_changes(self, base_ref: str) -> list[FileChange]:
        """Return what git itself reports: its diff against base_ref and its untracked files."""
        numstat = self._git.output(*NUMSTAT, base_ref, "--")
        listing = self._git.output("ls-files", "-z", "--others", "--exclude-standard")
        tracked = parse_numstat(numstat)
        untracked = [path for path in listing.split("\0") if path]
        # A path in both lists left the index (`git rm --cached`) while its file stayed
        # on disk: git calls it deleted and brand new at once, whatever its content.
        dropped = {change.path for change in tracked} & set(untracked)
        changes = [change for change in tracked if change.path not in dropped]
        changes += [FileChange(path=p, untracked=True) for p in untracked if p not in dropped]
        suspects = possibly_changed(self._git, self._root, base_ref, dropped)
        return changes + [c for path in suspects for c in self._unindexed(base_ref, path)]

    def _unindexed(self, base_ref: str, path: str) -> list[FileChange]:
        """Measure a file the index dropped against base_ref's copy; nothing if identical."""
        blob = f"{base_ref}:./{path}"
        numstat = self._git.output("diff", "--numstat", "-z", "--no-renames", blob, "--", path)
        # Git names this record relative to the repository, not to the project root.
        return [change.model_copy(update={"path": path}) for change in parse_numstat(numstat)]

    def resolve_commit(self, ref: str) -> str:
        """Return the full sha of ref, or explain why git cannot name that commit."""
        # ^{commit} rejects refs that exist but are not commits (e.g. annotated-tag trees).
        result = self._git.run("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        if not result.ok:
            raise CommandExecutionError(explain_unresolved(self._git, self._root, ref, result))
        return result.stdout.strip()
