"""ChangeSetPort implementation backed by git (diff vs base ref + untracked files)."""

import logging

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.ports import CommandRunnerPort

logger = logging.getLogger(__name__)

GIT_TIMEOUT_S = 30.0


class GitChangeSet:
    """Lists files changed since base_ref. Requires base_ref to resolve to a commit."""

    def __init__(self, runner: CommandRunnerPort, timeout_s: float = GIT_TIMEOUT_S) -> None:
        """Create the change set.

        Args:
            runner: Executes git commands in the project root.
            timeout_s: Timeout for each git call.
        """
        self._runner = runner
        self._timeout_s = timeout_s

    def changed_files(self, base_ref: str) -> tuple[str, ...]:
        """Union of tracked changes since base_ref and untracked, non-ignored files."""
        self.resolve_commit(base_ref)
        # `git diff <base>` compares the base with the working tree: committed,
        # staged and unstaged changes all show up. New files need ls-files.
        diff = self._git("diff", "--name-only", base_ref, "--")
        untracked = self._git("ls-files", "--others", "--exclude-standard")
        files = {line.strip() for line in (diff + "\n" + untracked).splitlines() if line.strip()}
        logger.debug("%d changed file(s) since %s", len(files), base_ref)
        return tuple(sorted(files))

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
