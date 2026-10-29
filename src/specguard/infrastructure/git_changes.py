"""ChangeSetPort implementation backed by git (diff vs base ref + untracked files)."""

import logging

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.ports import CommandRunnerPort

logger = logging.getLogger(__name__)

GIT_TIMEOUT_S = 30.0


class GitChangeSet:
    """Lists files changed since base_ref. Requires base_ref to resolve to a commit."""

    def __init__(self, runner: CommandRunnerPort, timeout_s: float = GIT_TIMEOUT_S) -> None:
        self._runner = runner
        self._timeout_s = timeout_s

    def changed_files(self, base_ref: str) -> tuple[str, ...]:
        self._ensure_commit(base_ref)
        diff = self._git("diff", "--name-only", base_ref, "--")
        untracked = self._git("ls-files", "--others", "--exclude-standard")
        files = {line.strip() for line in (diff + "\n" + untracked).splitlines() if line.strip()}
        logger.debug("%d changed file(s) since %s", len(files), base_ref)
        return tuple(sorted(files))

    def _ensure_commit(self, base_ref: str) -> None:
        argv = ("git", "rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}")
        if not self._runner.run(argv, self._timeout_s).ok:
            msg = (
                f"Base ref '{base_ref}' does not resolve to a commit. Make sure the project is "
                "a git repository with an initial commit (git add -A && git commit -m baseline)."
            )
            raise CommandExecutionError(msg)

    def _git(self, *args: str) -> str:
        result = self._runner.run(("git", "-c", "core.quotepath=off", *args), self._timeout_s)
        if not result.ok:
            detail = "timed out" if result.timed_out else result.stderr.strip()
            msg = f"git {args[0]} failed: {detail}"
            raise CommandExecutionError(msg)
        return result.stdout
