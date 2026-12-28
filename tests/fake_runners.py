"""In-memory fakes for the command-runner and change-set ports. No unittest.mock."""

from collections.abc import Sequence
from pathlib import Path

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import CommandResult, FileChange
from specguard.infrastructure.git_cli import git_argv

HEAD_SHA = "a" * 40
WORK_TREE = git_argv("rev-parse", "--is-inside-work-tree", "--show-cdup", "--show-toplevel")


class FakeCommandRunner:
    """Returns scripted results keyed by argv (success by default) and records calls."""

    def __init__(self, results: dict[tuple[str, ...], CommandResult] | None = None) -> None:
        """Script results for specific argv tuples."""
        self.results: dict[tuple[str, ...], CommandResult] = dict(results or {})
        self.calls: list[tuple[tuple[str, ...], float]] = []

    def run(self, argv: Sequence[str], timeout_s: float) -> CommandResult:
        """Record the call and return the scripted result, or exit 0."""
        self.calls.append((tuple(argv), timeout_s))
        return self.results.get(tuple(argv), CommandResult(exit_code=0))


def work_tree_answer(inside: str, way_up: str, top: Path | str) -> CommandResult:
    """Script git's three answers: is the root inside the work tree, the way up, its path."""
    return CommandResult(exit_code=0, stdout=f"{inside}\n{way_up}\n{top}\n")


def fake_git(
    root: Path, results: dict[tuple[str, ...], CommandResult] | None = None
) -> FakeCommandRunner:
    """Script a git whose repository and work tree are root, plus the given results."""
    (root / ".git").mkdir(exist_ok=True)
    return FakeCommandRunner({WORK_TREE: work_tree_answer("true", "", root), **(results or {})})


class FakeChangeSet:
    """Returns a fixed change set, resolves refs and ids from a table, and records queries."""

    def __init__(
        self,
        changes: Sequence[FileChange] = (),
        commits: dict[str, str] | None = None,
        directories: Sequence[str] = (),
    ) -> None:
        """Configure the changes, the resolvable refs (default: HEAD only) and directories."""
        self.directories = tuple(directories)
        self.changes = tuple(changes)
        self.commits = dict(commits if commits is not None else {"HEAD": HEAD_SHA})
        self.refs: list[str] = []

    def resolve_commit(self, ref: str) -> str:
        """Return the sha configured for ref, or ref itself if it is one, or raise like git."""
        known = {sha: sha for sha in self.commits.values()} | self.commits
        if ref not in known:
            raise CommandExecutionError(f"Base ref '{ref}' does not resolve to a commit.")
        return known[ref]

    def changes_since(self, base_ref: str) -> tuple[FileChange, ...]:
        """Record base_ref and return the configured changes."""
        self.refs.append(base_ref)
        return self.changes

    def is_directory(self, rel_path: str) -> bool:
        """Return True for a configured directory."""
        return rel_path in self.directories


class FakeRepoScanner:
    """Returns a fixed file list and counts how often it was scanned."""

    def __init__(self, files: Sequence[str] = ()) -> None:
        """Configure the files every scan reports."""
        self.files = tuple(files)
        self.scans = 0

    def list_files(self) -> tuple[str, ...]:
        """Count the scan and return the configured files."""
        self.scans += 1
        return self.files
