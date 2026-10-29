"""ChangeSetPort implementation backed by git (numstat vs base ref + untracked files)."""

import logging

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import FileChange
from specguard.domain.system_ports import CommandRunnerPort

logger = logging.getLogger(__name__)

GIT_TIMEOUT_S = 30.0


def _count(field: str) -> int:
    """Parse a numstat count; git prints '-' for binary files, which carry no lines."""
    return 0 if field == "-" else int(field)


def parse_numstat(output: str) -> list[FileChange]:
    """Parse `git diff --numstat -z --no-renames` output into FileChanges.

    Each record is "added<TAB>deleted<TAB>path" terminated by NUL; NUL framing keeps
    paths containing tabs, newlines or quotes intact.
    """
    changes: list[FileChange] = []
    for record in filter(None, output.split("\0")):
        added, deleted, path = record.split("\t", 2)
        changes.append(FileChange(path=path, added=_count(added), deleted=_count(deleted)))
    return changes


def flagged_paths(listing: str) -> list[str]:
    """Parse `git ls-files -v -z`: tag 'S' is skip-worktree, a lowercase tag assume-unchanged."""
    return [r[2:] for r in filter(None, listing.split("\0")) if r[0] == "S" or r[0].islower()]


class GitChangeSet:
    """Reports files changed since base_ref. Requires base_ref to resolve to a commit."""

    def __init__(self, runner: CommandRunnerPort, timeout_s: float = GIT_TIMEOUT_S) -> None:
        """Create the change set.

        Args:
            runner: Executes git commands in the project root.
            timeout_s: Timeout for each git call.
        """
        self._runner = runner
        self._timeout_s = timeout_s

    def changes_since(self, base_ref: str) -> tuple[FileChange, ...]:
        """Tracked changes since base_ref plus untracked, non-ignored files (see port)."""
        self.resolve_commit(base_ref)
        # `git diff <base>` compares the base with the working tree, so committed,
        # staged and unstaged edits all count. Renames become delete + add.
        # --relative keeps paths relative to the project root even when it is a
        # subdirectory of the repository, matching `ls-files` and the spec's touches.
        numstat = self._git("diff", "--numstat", "-z", "--no-renames", "--relative", base_ref, "--")
        untracked = self._git("ls-files", "-z", "--others", "--exclude-standard")
        changes = parse_numstat(numstat)
        changes += [FileChange(path=p, untracked=True) for p in filter(None, untracked.split("\0"))]
        changes += self._hidden_changes(base_ref, {change.path for change in changes})
        logger.debug("%d changed file(s) since %s", len(changes), base_ref)
        return tuple(sorted(changes, key=lambda change: change.path))

    def _hidden_changes(self, base_ref: str, known: set[str]) -> list[FileChange]:
        """Edits git diff cannot see: flagged skip-worktree or assume-unchanged files.

        An agent could flag a locked test and then edit it invisibly. Flagged files are
        rare, so each is compared by content hash with its version at base_ref.
        """
        flagged = flagged_paths(self._git("ls-files", "-v", "-z"))
        hidden = [p for p in flagged if p not in known and self._differs(base_ref, p)]
        return [FileChange(path=path) for path in hidden]

    def _differs(self, base_ref: str, path: str) -> bool:
        """Return True if the file on disk differs from (or is absent at) base_ref."""
        current = self._runner.run(("git", "hash-object", "--", path), self._timeout_s)
        if not current.ok:
            return False  # Not on disk (e.g. outside a sparse checkout): nothing was edited.
        at_base = ("git", "rev-parse", "--verify", "--quiet", f"{base_ref}:./{path}")
        base = self._runner.run(at_base, self._timeout_s)
        return not base.ok or base.stdout.strip() != current.stdout.strip()

    def resolve_commit(self, ref: str) -> str:
        """Return the full sha of ref, failing fast with guidance when there is none."""
        # ^{commit} rejects refs that exist but are not commits (e.g. annotated-tag trees).
        argv = ("git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        result = self._runner.run(argv, self._timeout_s)
        if not result.ok:
            msg = (
                f"Base ref '{ref}' does not resolve to a commit. Make sure the project is "
                "a git repository with an initial commit (git add -A && git commit -m baseline)."
            )
            raise CommandExecutionError(msg)
        return result.stdout.strip()

    def _git(self, *args: str) -> str:
        """Run a git subcommand and return stdout, raising on any failure."""
        # quotepath=off keeps non-ASCII paths readable instead of octal-escaped.
        result = self._runner.run(("git", "-c", "core.quotepath=off", *args), self._timeout_s)
        if not result.ok:
            detail = "timed out" if result.timed_out else result.stderr.strip()
            msg = f"git {args[0]} failed: {detail}"
            raise CommandExecutionError(msg)
        return result.stdout
