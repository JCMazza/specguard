"""What is on disk, in git's terms: a path's kind, and whether it is the object git holds."""

from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

from specguard.infrastructure.git_cli import GitCli, failure

# Windows refuses a command line longer than 32,767 characters. Half of that leaves
# room for the program, its options and characters that take two UTF-16 units.
ARGV_BUDGET = 16_000
# The status git exits with when it gives up, here at a path it cannot read.
_FATAL = 128


def lstat_mode(path: Path) -> int | None:
    """Return the mode of whatever is at path, a link itself included, or None if nothing is."""
    try:
        return path.lstat().st_mode
    except OSError:
        return None


def batches(paths: Sequence[str], budget: int = ARGV_BUDGET) -> Iterator[list[str]]:
    """Split paths into runs that fit one command line; every run holds at least one path."""
    batch: list[str] = []
    size = 0
    for path in paths:
        if batch and size + len(path) > budget:
            yield batch
            batch = []
            size = 0
        batch.append(path)
        size += len(path) + 1
    if batch:
        yield batch


def files_matching(git: GitCli, expected: Mapping[str, str]) -> frozenset[str]:
    """Return the paths whose file on disk hashes to the blob id expected for it.

    Git hashes a whole batch of files per process, applying the filters it applies when
    it stores them. A path it cannot read matches nothing.

    Raises:
        CommandExecutionError: git timed out or could not be started.
    """
    hashed = (pair for batch in batches(sorted(expected)) for pair in _blob_ids(git, batch))
    return frozenset(path for path, blob in hashed if expected[path] == blob)


def _blob_ids(git: GitCli, paths: list[str]) -> list[tuple[str, str]]:
    """Return (path, blob id) for every path git can hash, in as few processes as it takes."""
    hashed: list[tuple[str, str]] = []
    while paths:
        result = git.run("hash-object", "--", *paths)
        if not result.ok and result.exit_code != _FATAL:
            raise failure("hash-object", result)
        ids = result.stdout.split()
        hashed += zip(paths, ids, strict=False)
        # Git prints one id per path until it stops at one it cannot hash: skip that one.
        paths = paths[len(ids) + 1 :]
    return hashed


def same_target(git: GitCli, link: Path, blob: str) -> bool:
    """Return True if the symbolic link on disk points where the link stored as blob does."""
    recorded = git.output("cat-file", "blob", blob)
    return link.readlink() == Path(recorded)


def same_commit(git: GitCli, submodule: Path, commit: str) -> bool:
    """Return True if the submodule is clean on the given commit, or is not checked out."""
    if not (submodule / ".git").exists():
        # Git itself reads a submodule directory that holds no repository as unchanged.
        return True
    status = git.run(
        "-C", str(submodule), "--no-optional-locks", "status", "--porcelain=2", "--branch"
    )
    lines = status.stdout.splitlines()
    # Header lines start with '#'; any other line is an edited or untracked file. A git
    # that fails prints no header, so it does not pass for a clean submodule either.
    clean = all(line.startswith("#") for line in lines)
    return clean and f"# branch.oid {commit}" in lines
